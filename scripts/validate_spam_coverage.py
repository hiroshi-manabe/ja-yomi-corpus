"""Draw and score frozen spam-filter audit frames for Japanese FineWeb2."""

import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import gzip
import hashlib
from itertools import chain
import json
import math
from pathlib import Path
import random

import audit_spam_families as discovery
import regional_rewrite
from projected_parquet import ProjectedShardReader
from quality_policy import load_quality_selector, policy_sha256
from register_audit import name_of_site
from selection_manifest import _publish
import source_snapshot as source
import spam_coverage_gate as gate
import spam_structural_patterns as structural
import word_salad_filter
from word_salad_filter import WordSaladFilter


RETAINED_TARGET = 1500
PASS_RATE = .95
FAMILY_RATE = .90


def load(path):
    return json.loads(Path(path).read_bytes())


def save(path, value):
    _publish(Path(path), (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2)+"\n").encode())


def fingerprint(path, review):
    paths = [__file__, discovery.__file__, gate.__file__, word_salad_filter.__file__]
    return {"revision": source.REVISION, "experimental_version": gate.VERSION, "quality_policy_sha256": policy_sha256(),
            "files_sha256": {Path(p).name: hashlib.sha256(Path(p).read_bytes()).hexdigest() for p in paths},
            "review_sha256": review.review_sha256, "plan_sha256": hashlib.sha256(path.read_bytes()).hexdigest()}


def draw_plan(args):
    omit = set()
    for folder in args.previous:
        if folder.is_file():
            omit.update(f"{n:03}-{g:04}.json.gz" for n,g in load(folder)["groups"])
        else:
            omit.update(f.name.removeprefix("scan-") for pattern in ("*.json.gz", "candidates*/*.json.gz")
                        for f in folder.glob(pattern))
    catalog = source.shards()
    if not 1 <= args.groups <= len(catalog) or args.width < 1:
        raise ValueError("Group count and rows per group must be positive and within the source")
    randomizer = random.Random(args.seed)
    jobs = []
    for shard in sorted(randomizer.sample(catalog, args.groups), key=lambda s:s.number):
        available = [g for g in range(shard.groups) if f"{shard.number:03}-{g:04}.json.gz" not in omit]
        jobs.append([shard.number, randomizer.choice(available)])
    save(args.plan, {"revision": source.REVISION, "seed": args.seed, "groups": jobs,
                     "rows_per_group": args.width, "retained_target": RETAINED_TARGET})


def fetch_group(job):
    shard, group, seed, width = job
    with ProjectedShardReader(shard) as reader:
        rows = list(reader.rows(group, columns=("text", "url", "dump")))
    return random.Random(f"{seed}:{shard.number}:{group}").sample(rows, min(width, len(rows)))


def scan(args):
    plan = load(args.plan)
    if plan["revision"] != source.REVISION:
        raise ValueError("Wrong source revision")
    output = args.output
    output.mkdir(parents=True, exist_ok=True, mode=0o700)
    review = WordSaladFilter(args.review)
    binding = fingerprint(args.plan, review)
    specialists = None
    if getattr(args, "spam_specialists", False):
        import spam_specialists as specialists

        binding["specialist_screen"] = {**specialists.receipt(), "decision_scope": "document"}
    if args.structural or specialists:
        binding["structural_screen"] = {
            "version": structural.VERSION,
            "sha256": hashlib.sha256(Path(structural.__file__).read_bytes()).hexdigest(),
            "regional_sha256": hashlib.sha256(Path(regional_rewrite.__file__).read_bytes()).hexdigest(),
            "references_sha256": hashlib.sha256(args.structural_offers.read_bytes()).hexdigest()
            if args.structural_offers else None,
        }
    patterns = None
    if args.audit_patterns:
        import spam_audit_patterns

        patterns = spam_audit_patterns.AuditPatterns(load(args.audit_reference) if args.audit_reference else None,
                                                    source.REVISION)
        binding["audit_patterns"] = {
            "sha256": hashlib.sha256(Path(spam_audit_patterns.__file__).read_bytes()).hexdigest(),
            "reference_sha256": hashlib.sha256(args.audit_reference.read_bytes()).hexdigest()
            if args.audit_reference else None,
        }
    source_evidence = None
    publisher_blocklist = None
    if blocklist_path := getattr(args, "publisher_blocklist", None):
        from spam_publisher_blocklist import PublisherBlocklist

        publisher_blocklist = PublisherBlocklist(blocklist_path)
        if publisher_blocklist.revision != source.REVISION:
            raise ValueError("Publisher blocklist evidence belongs to a different FineWeb2 revision")
        binding["publisher_blocklist"] = publisher_blocklist.receipt()
    if args.source_evidence:
        import spam_source_evidence

        source_evidence = spam_source_evidence.SourceEvidence(load(args.source_evidence), source.REVISION)
        binding["source_evidence"] = {
            "sha256": hashlib.sha256(Path(spam_source_evidence.__file__).read_bytes()).hexdigest(),
            "scopes_sha256": hashlib.sha256(args.source_evidence.read_bytes()).hexdigest(),
        }
    translator = None
    recovery = None
    if args.recover_source_below_risk is not None:
        from spam_precision_policy import SourceRecovery

        recovery = SourceRecovery(args.recover_source_below_risk)
        binding["source_evidence"]["recovery"] = recovery.receipt()
    if args.translation_screen:
        import translation_quality

        translator = translation_quality.TranslationScreen(
            load(args.translation_scopes) if args.translation_scopes else None, source.REVISION)
        binding["translation_screen"] = {
            "files_sha256": translation_quality.fingerprint(),
            "scope_sha256": hashlib.sha256(args.translation_scopes.read_bytes()).hexdigest()
            if args.translation_scopes else None,
        }
    binding["fluency_screen"] = {"threshold":gate.FluencyScreen.threshold} if args.fluency else None
    reference_files = [f for folder in args.reference_frame for f in sorted(folder.glob("*.json.gz"))]
    binding["reference_frames"] = [
        {"file": f.name, "sha256": hashlib.sha256(f.read_bytes()).hexdigest()} for f in reference_files
    ]
    frozen = output/"frozen.json"
    if frozen.exists():
        if load(frozen) != binding:
            raise ValueError("Existing scan checkpoints use a different frozen configuration")
    else:
        save(frozen, binding)
    catalog = source.shards()
    jobs = [(catalog[n], g, plan["seed"], plan["rows_per_group"]) for n,g in plan["groups"]]
    base = load_quality_selector(args.models)
    fluency = gate.FluencyScreen(args.models/"rinna-gpt2-xsmall-int8") if args.fluency else None
    entries = []
    counts = Counter()
    decisions = {}

    def evaluate(job):
        shard, group, _, _ = job
        chunk = output/f"scan-{shard.number:03}-{group:04}.json.gz"
        if chunk.exists():
            return json.loads(gzip.decompress(chunk.read_bytes()))
        records = fetch_group(job)
        packet = {"pages": [], "candidates": []}
        for row, record in records:
            candidate = discovery.inspect(row, record, plan["seed"])
            if candidate:
                packet["candidates"].append(candidate)
            reason = review.reason(record["text"], row=row) or gate.document_reason(record["text"], record["url"])
            item = {"row":row,"reason":reason,"dump":record["dump"],
                    "host":discovery.urlsplit(record["url"]).hostname if candidate else None}
            if reason is None:
                item["entries"] = [(e.start,e.end) for e in base.candidates(record,row)]
                if item["entries"] and fluency is not None:
                    score = fluency.score(record["text"])
                    if score is not None and score >= fluency.threshold:
                        item.update(reason="fluency_screen", entries=[])
            if item.get("entries"):
                item["record"] = record
            packet["pages"].append(item)
        _publish(chunk,gzip.compress(json.dumps(packet,ensure_ascii=False).encode(),mtime=0))
        return packet

    pool = ThreadPoolExecutor(max_workers=args.workers)
    candidate_pages = []
    try:
        for packet in pool.map(evaluate,jobs):
            counts["groups"] += 1
            counts["raw"] += len(packet["pages"])
            counts.update(p["reason"] or ("eligible" if p["entries"] else "native_selection") for p in packet["pages"])
            decisions.update((p["row"], {k:v for k,v in p.items() if k!="record"}) for p in packet["pages"])
            entries.extend(p for p in packet["pages"] if p.get("entries"))
            candidate_pages.extend(packet["candidates"])
            if counts["groups"] % 6 == 0:
                print(json.dumps(dict(counts)),flush=True)
    finally:
        pool.shutdown()
    def peer_pages():
        for path in reference_files:
            data = json.loads(gzip.decompress(path.read_bytes()))
            if data["revision"] != source.REVISION:
                raise ValueError("Template reference is from a different source")
            yield from data["pages"]

    pairs = discovery.source_pairs(chain(peer_pages(),candidate_pages),broad=True,
                                   target_rows={p["row"] for p in candidate_pages})
    overlays = gate.pair_overlays(pairs, {p["row"]: len(p["record"]["text"]) for p in entries})
    additions = {}
    removed_by_reason = Counter()
    affected = {}
    if args.structural or specialists:
        references = load(args.structural_offers) if args.structural_offers else {}
        if references and references["revision"] != source.REVISION:
            raise ValueError("Structural references do not belong to the pinned source")
        records = {p["row"]: p["record"] for p in entries}
        offers = references.get("offers", ())
        evidence = structural.structural_overlays(records, pairs, offers)
        if args.structural:
            additions = evidence
        if specialists:
            for row, marks in specialists.specialist_overlays(records, pairs, offers,
                                                               structural_evidence=evidence).items():
                additions.setdefault(row, {}).update(marks)
    by_period = defaultdict(list)
    for item in entries:
        blocked = overlays.get(item["row"], ())
        if not specialists:
            item["entries"] = [(a,b) for a,b in item["entries"] if not any(a<d and c<b for c,d in blocked)]
        before = item["entries"]
        reasons = dict(additions.get(item["row"], {}))
        if specialists and blocked:
            reasons["corroborated-template-pair"] = blocked
        if patterns:
            record = item["record"]
            reasons.update(patterns.overlays(record["text"], record["url"]))
        if (source_evidence and not source_evidence.lane(item["record"])
                and not (recovery and recovery.accepts(item["record"]))):
            reasons["source_evidence_required"] = [(0, len(item["record"]["text"]))]
        if publisher_blocklist:
            record = item["record"]
            if scope := publisher_blocklist.match(record["url"]):
                reasons[f"publisher_blocklist:{scope}"] = [(0, len(record["text"]))]
            elif form := publisher_blocklist.source_form(record["url"]):
                form_reason, scope = form
                reasons[f"{form_reason}:{scope}"] = [(0, len(record["text"]))]
        if specialists:
            reasons = specialists.blocking_spans(reasons, len(item["record"]["text"]))
        if translator and before:
            record = item["record"]
            reasons.update(translator.overlays(record["text"], record["url"]))
        if reasons:
            removed = {reason: [(a, b) for a, b in before if any(a < hi and lo < b for lo, hi in spans)]
                       for reason, spans in reasons.items()}
            removed = {reason: spans for reason, spans in removed.items() if spans}
            if removed:
                removed_set = {span for spans in removed.values() for span in spans}
                item["entries"] = [span for span in before if span not in removed_set]
                affected[item["row"]] = {"removed": removed, "remaining": item["entries"]}
                removed_by_reason.update({reason: len(spans) for reason, spans in removed.items()})
        decisions[item["row"]]["entries"] = item["entries"]
        if item["entries"]:
            by_period[item["dump"].split("-")[2]].append(item)
    # A simple random draw from the pooled retained frame; keep dates for post-stratification.
    population = sorted((item for batch in by_period.values() for item in batch),key=lambda x:x["row"])
    rng = random.Random(f'{plan["seed"]}:retained')
    chosen = rng.sample(population,min(plan["retained_target"],len(population)))
    out = []
    for p in chosen:
        text=p["record"]["text"]
        out.append({"row":p["row"],"dump":p["dump"],"passages":[
            {"start":a,"end":b,"text":text[a:b],"before":text[max(0,a-116):a],"after":text[b:b+116]}
            for a,b in p["entries"]]})
    if (args.structural or specialists or args.audit_patterns or args.source_evidence
            or publisher_blocklist or args.translation_screen):
        save(output / "structural-changes.json", {"affected": affected, "removed_by_reason": removed_by_reason})
    save(output/"outcomes.json",decisions)
    save(output/"survivor-review.json",out)
    save(output/"discovery-pairs.json",pairs)
    save(output/"discovery-excerpts.json",[p for p in candidate_pages if p["lane"]])
    save(output/"receipt.json",{"frozen":binding,"stages":counts,"retained_by_period":{k:len(v) for k,v in by_period.items()},
                               "survivor_draw":len(out),"distinct_grouped_sites":len({
                                   name_of_site(discovery.urlsplit(p["record"]["url"]).hostname or "") for p in chosen
                               })})


def lower_bound(hits, n, alpha=.05):
    # Invert the exact binomial upper tail for a one-sided Clopper–Pearson bound.
    if not n or not hits:
        return 0.
    lo,hi = 0.,1.
    for _ in range(55):
        p = (lo+hi)/2
        tail = sum(math.exp(math.lgamma(n+1)-math.lgamma(k+1)-math.lgamma(n-k+1)
                            + k*math.log(p)+(n-k)*math.log1p(-p)) for k in range(hits,n+1))
        if tail < alpha:
            lo=p
        else:
            hi=p
    return (lo+hi)/2


def score(args):
    audit=load(args.audit)
    counts=defaultdict(Counter)
    campaigns=defaultdict(set)
    seen=set()
    for record in audit["positives"]:
        row=record["row"]
        if row in seen:
            raise ValueError("Duplicate positive row")
        seen.add(row)
        group=record["family"]
        counts[group]["n"]+=1
        counts[group]["hits"]+=record["excluded"] is True
        campaigns[group].add(record["campaign"])
    overall=Counter()
    rows={}
    for group,c in sorted(counts.items()):
        overall.update(c)
        rows[group]=dict(c,campaigns=len(campaigns[group]),recall=c["hits"]/c["n"],
                         lower_95=lower_bound(c["hits"],c["n"]))
    n=overall["n"]
    summary={"heldout":rows,"positive_count":n,"overall_recall":overall["hits"]/n if n else None,
             "overall_lower_95":lower_bound(overall["hits"],n) if n else None}
    target={*audit["major_families"]}
    summary["recall_pass"]=(bool(n and target) and summary["overall_recall"]>=PASS_RATE and target<=rows.keys()
                            and all(rows[k]["recall"]>=FAMILY_RATE and rows[k]["campaigns"]>=2
                                    and rows[k]["n"]>=20 for k in target))
    survivors=audit["survivors"]
    rids={r["row"] for r in survivors}
    if len(rids)!=len(survivors):
        raise ValueError("Duplicate survivor row")
    draw_ids = {r["row"] for r in load(args.draw)} if args.draw else set()
    if draw_ids and not rids <= draw_ids:
        raise ValueError("A survivor label is outside the frozen random draw")
    reviewed=[r for r in survivors if r["verdict"] in {"clear","miss"}]
    misses=sum(r["verdict"]=="miss" for r in reviewed)
    summary.update(survivors_reviewed=len(reviewed),survivor_misses=misses,
                   zero_miss_upper_95=1-.05**(1/len(reviewed)) if reviewed and not misses else None,
                   survivor_pass=(len(reviewed)==len(rids)==len(draw_ids)==RETAINED_TARGET
                                  and not misses))
    done = [r for r in audit["discovery"] if r["complete"] is True]
    discovery_frames = [set(map(tuple,r.get("groups",[]))) for r in done]
    disjoint = all(g and not any(g & older for older in discovery_frames[:i])
                   for i,g in enumerate(discovery_frames))
    summary["novelty_pass"] = (len({r["method"] for r in done}) >= 2 and disjoint
                               and all(not r["new_mechanisms"] for r in done))
    controls = audit.get("genre_controls",{})
    required = {"specialist","informal","adult","locality"}
    summary["genre_control_pass"] = required <= controls.keys() and all(
        controls[k]["rejected_reviewed"] > 0 and controls[k]["usable_retained"] > 0 for k in required
    )
    summary["pass"] = all(summary[k] for k in ("recall_pass","survivor_pass","novelty_pass","genre_control_pass"))
    print(json.dumps(summary,ensure_ascii=False,indent=2))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    commands=parser.add_subparsers(required=True)
    plan=commands.add_parser("plan")
    plan.add_argument("plan",type=Path)
    plan.add_argument("--previous",type=Path,action="append",default=[])
    plan.add_argument("--seed",type=int,required=True)
    plan.add_argument("--groups",type=int,default=54)
    plan.add_argument("--width",type=int,default=280)
    plan.set_defaults(action=draw_plan)
    run=commands.add_parser("scan")
    run.add_argument("plan",type=Path)
    run.add_argument("output",type=Path)
    run.add_argument("--models",type=Path,required=True)
    run.add_argument("--review",type=Path,required=True)
    run.add_argument("--workers",type=int,default=8)
    run.add_argument("--fluency",action="store_true",help="Evaluate the experimental local language-model screen")
    run.add_argument("--reference-frame",type=Path,action="append",default=[],
                     help="Extra template witnesses from an earlier development scan")
    run.add_argument("--structural", action="store_true", help="Trial grounded book, locality, and extraction checks")
    run.add_argument("--structural-offers", type=Path, help="Optional pinned book observations from earlier samples")
    run.add_argument("--spam-specialists", action="store_true", help="Trial type-specific spam and extraction checks")
    run.add_argument("--audit-patterns", action="store_true", help="Use the additional sentence-audit patterns")
    run.add_argument("--audit-reference", type=Path, help="Pinned local observations of corroborated spam sources")
    from spam_publisher_blocklist import DEFAULT_REGISTRY
    publisher = run.add_mutually_exclusive_group()
    publisher.add_argument("--publisher-blocklist", nargs="?", type=Path, const=DEFAULT_REGISTRY,
                           help="Exclude only corroborated spam URL scopes. Uses the bundled registry by default.")
    publisher.add_argument("--source-evidence", type=Path, help="Replay the historical publisher allowlist")
    run.add_argument("--translation-screen", action="store_true", help="Omit overt translation defects")
    run.add_argument("--translation-scopes", type=Path, help="Verified translated pages and archived publications")
    run.add_argument("--recover-source-below-risk", type=int, help="Trial recovery of publisher-screen rejections")
    run.set_defaults(action=scan)
    label=commands.add_parser("score")
    label.add_argument("audit",type=Path)
    label.add_argument("--draw",type=Path,help="The original, complete frozen survivor draw")
    label.set_defaults(action=score)
    args=parser.parse_args()
    if getattr(args, "audit_reference", None) and not args.audit_patterns:
        parser.error("--audit-reference needs --audit-patterns")
    if getattr(args, "translation_scopes", None) and not args.translation_screen:
        parser.error("--translation-scopes needs --translation-screen")
    if getattr(args, "recover_source_below_risk", None) is not None and (
            not args.source_evidence or not args.audit_patterns):
        parser.error("--recover-source-below-risk needs --source-evidence and --audit-patterns")
    args.action(args)


if __name__=="__main__":
    main()
