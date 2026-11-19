"""Check two registered kanji against source context in the selection's already measured positive shards."""
import argparse
import inspect
import json
import unicodedata
from collections import Counter, defaultdict
from itertools import groupby
from pathlib import Path

import audit_final_selection as audit
import coverage_final as coverage
import external_selection
import precision_policy
import reference_glyph_fates as study
import selection_manifest as manifest
import source_snapshot as source
from projected_parquet import ProjectedShardReader
from verify_local_allocation_tax import CORE, LOGICAL, OLD, POLICY, digest


GLYPHS = ("摑", "鉉")
# Original, minimum-five sample table, including kanji/摑=[5,5.5] and kanji/鉉=[5,3.0].
REFERENCE_TABLE = "fc3fb8c59278632cbbbcb0e8fa6ac084b7c79e130a43eb711eed9c1edcc05490"
REFERENCE = {"documents": 1980, "minimum_sample_support": 5, "sha256": CORE}
Q4_PLAN = "08b6d5e33925a6e235530590600e9e5f576b79e6449825075cf59a321cb070e4"
Q4_LOGICAL = "b18c29988104a1616b693e843487d9eb67aab4fdc2846e86bdedd384ca50182c"
VESSEL_CUES = ("鉄瓶", "土瓶", "薬缶", "やかん", "ヤカン", "茶釜", "釜", "鍋")
EXACT_HANDLE = (*study.VESSEL, "鉉【つる】", "鉉（ツル）", "鉉(ツル)", "鉉【ツル】")
KINDS = {"摑": ("specified_okurigana", "unclassified"),
         "鉉": ("reference_given_name_spelling", "explicit_handle_expression", "same_center_vessel_cue", "unclassified")}
ZERO = {"occurrences": 0, "documents": 0, "sites_capped_at_four": 0}


def occurrences(center):
    for match in study.HIT.finditer(center):
        i, g = match.start(), match[0]
        if g == "摑":
            kind = "specified_okurigana" if study.OKURIGANA.match(center, i) else "unclassified"
        elif i and center[i-1:i+1] in ("武鉉", "世鉉"):
            kind = "reference_given_name_spelling"
        elif any(i >= term.index(g) and center.startswith(term, i-term.index(g)) for term in EXACT_HANDLE):
            kind = "explicit_handle_expression"
        else:
            kind = "same_center_vessel_cue" if any(cue in center for cue in VESSEL_CUES) else "unclassified"
        yield g, kind


class Totals:
    def __init__(self):
        self.counts, self.docs, self.sites = Counter(), Counter(), {}

    def page(self, centers, url):
        found = Counter()
        for center in centers:
            for glyph, kind in occurrences(center):
                found[glyph] += 1
                found[glyph, kind] += 1
        if found:
            self.counts.update(found)
            self.docs.update(found.keys())
            site = coverage.site_hash(url)
            if site:
                for key in found:
                    coverage.merge_sites(self.sites, key, (site,))
        return bool(found)

    def merge(self, other):
        self.counts.update(other.counts)
        self.docs.update(other.docs)
        for key, sites in other.sites.items():
            coverage.merge_sites(self.sites, key, sites)

    def value(self, key):
        return coverage.measure_key(key, self.counts, self.docs, self.sites)

    def report(self):
        return {g: {"any": self.value(g), "contexts": {k:self.value((g,k)) for k in KINDS[g]}} for g in GLYPHS}


def current_plan(policy):
    # The key recipe from coverage_final.assess. Only the public reference's full canonical hash is needed.
    return digest({"program": coverage.web_cache_program(), "policy": policy, "reference": REFERENCE_TABLE,
                   "unicode": unicodedata.unidata_version, "probes": {k:[v.pattern,v.flags] for k,v in coverage.FORM_PROBES.items()},
                   "upstream_functions": [inspect.getsource(f) for f in (coverage.register_audit.name_of_site,
                       coverage.kana_balance.katakana_runs, coverage.fineweb_pilot.is_kanji, coverage.kanji_pair_pilot.reconstruct_sample)],
                   "katakana_ranges": [r.pattern for r in (coverage.kana_balance.CARRIERS, coverage.kana_balance.KATAKANA,
                                                           coverage.kana_balance.KATAKANA_LETTER)]})


def compare_checkpoint(observed, stats):
    for glyph in GLYPHS:
        key = "kanji/" + glyph
        sites = stats["sites"].get(key, [])
        expected_sites = None if sites is None else set(sites)
        if (observed.counts[glyph] != stats["counts"].get(key, 0)
                or observed.docs[glyph] != stats["support"].get(key, 0)
                or observed.sites.get(glyph, set()) != expected_sites):
            raise ValueError("Recovered occurrences, documents or capped original site identities differ from coverage")


def scan(shard, db, observer=None):
    observed, sentences, documents = Totals(), 0, 0
    with ProjectedShardReader(shard) as reader:
        for group, entries, _ in db.blocks():
            if group != reader.groups[group.number]:
                raise ValueError("Parquet and manifest geometry differ")
            if not entries:
                continue
            byrow = {row:list(items) for row,items in groupby(entries, key=lambda e:e.row)}
            visited = 0
            for row, record in reader.rows(group.number, columns=("text","url")):
                if row != group.first_row + visited:
                    raise ValueError("Unexpected row order")
                visited += 1
                selected = byrow.pop(row, ())
                if not selected:
                    continue
                try:
                    centers = [e.recover(record["text"]) for e in selected]
                except ValueError:
                    raise ValueError("Selected source coordinates or digest changed") from None
                if observed.page(centers, record["url"]) and observer:
                    observer(shard, group, row, record, selected, centers)
                documents += 1
                sentences += len(selected)
            if byrow or visited != group.rows:
                raise ValueError("Source group incomplete")
    return observed, sentences, documents


def web(directory, cache, plan, policy, summaries, observer=None):
    totals = Totals()
    positive, sentences, documents = [], 0, 0
    catalog = source.shards()
    for summary in summaries:
        n = summary["number"]
        stats = coverage.read_checkpoint(cache/plan/f"{n:03d}.json.gz", plan, summary["logical_sha256"])
        if stats["sentences"] != summary["sentences"] or stats["shard"] != n:
            raise ValueError("Checkpoint belongs to a different source shard or selection volume")
        observed = Totals()
        if any(stats["counts"].get("kanji/"+g, 0) for g in GLYPHS):
            positive.append(n)
            with manifest.ShardManifest(directory, catalog[n], policy, readonly=True) as db:
                observed, replayed, pages = scan(catalog[n], db, observer)
            if (replayed, pages) != (stats["sentences"], stats["documents"]):
                raise ValueError("Shard replay missed selected centers or documents")
        compare_checkpoint(observed, stats)
        totals.merge(observed)
        sentences += stats["sentences"]
        documents += stats["documents"]
    return totals, {"policy": policy, "coverage_plan": plan,
                    "ordered_logical_hashes_sha256": digest([s["logical_sha256"] for s in summaries]),
                    "shards_checked": len(summaries), "positive_shards_replayed": positive,
                    "verified_zero_shards_skipped": len(summaries)-len(positive),
                    "sentences": sentences, "documents": documents, "glyphs": totals.report()}


def external(directory, settings, inventory):
    selection = settings.get("external_selection_sha256")
    records = []
    if selection:
        evidence = json.loads((directory/"external-selection.json").read_bytes())
        if digest(evidence) != selection:
            raise ValueError("Unbound external selection")
        records = external_selection.resolve(evidence)
    by_work, sites, seen = defaultdict(list), {}, set()
    for r in records:
        work = (r["origin"], r["work_id"])
        span = (work, r["start"], r["end"])
        site = coverage.site_hash(r["source_url"])
        if span in seen or not site or sites.setdefault(work,site) != site:
            raise ValueError("Duplicate external center or inconsistent publisher")
        seen.add(span)
        by_work[work].append(r)
    if (len(records),len(by_work)) != (inventory.get("external_sentences",0),inventory.get("external_sources",0)):
        raise ValueError("External counts differ from the assembled inventory")
    stats = Totals()
    for group in by_work.values():
        stats.page((r["surface"] for r in group), group[0]["source_url"])
    return stats, {"selection_sha256": selection, "sentences": len(records), "works": len(by_work), "glyphs": stats.report()}


def check_gaps(totals, report):
    gaps = report["reference_forms_in_fewer_than_four_sites"]
    for g in GLYPHS:
        measured = totals.value(g)
        gap = gaps.get("kanji/" + g)
        if measured["sites_capped_at_four"] < coverage.SITE_LIMIT:
            if gap is None or any(measured[k] != gap[k] for k in ZERO):
                raise ValueError("Rare glyph totals differ from the completed coverage report")
        elif gap is not None:
            raise ValueError("Coverage report disagrees on original site support")


def final(directory, checkpoints, report_path):
    report = json.loads(report_path.read_bytes())
    settings, policy = audit.policy(directory)
    catalog = source.shards()
    if (settings.get("method") != "limit_identical_surfaces" or settings.get("source") != source.REVISION
            or report["source"] != source.REVISION or report["policy"] != policy or report["reference"] != REFERENCE
            or report["scope"] != "complete_selection" or report["shard_numbers"] != list(range(len(catalog)))
            or "assembled_coverage" not in report):
        raise ValueError("Require full assembled coverage for the original reference and exact policy")
    inventory = manifest._inventory(directory, policy, False)
    ordered = [s["logical_sha256"] for s in inventory["shards"]]
    if (digest(ordered) != report["ordered_logical_hashes_sha256"] or inventory["sentences"] != report["sentences_replayed"]):
        raise ValueError("Coverage and complete local manifests disagree")
    stats, verified = web(directory, checkpoints, current_plan(policy), policy, inventory["shards"])
    if verified["documents"] != report["contributing_documents"]:
        raise ValueError("Original document counts differ")
    check_gaps(stats, report)
    extras, companion = external(directory, settings, inventory)
    full = report["assembled_coverage"]
    published = full["external"]
    if (companion["selection_sha256"],companion["sentences"],companion["works"]) != (
            published["selection_sha256"],published["sentences_replayed"],published["contributing_works"]):
        raise ValueError("External companion differs from coverage")
    if (verified["sentences"] + companion["sentences"], verified["documents"] + companion["works"]) != (
            full["combined"]["sentences_replayed"], full["combined"]["contributing_documents"]):
        raise ValueError("Assembled sentence and document totals differ from the checked strata")
    combined = Totals()
    combined.merge(stats)
    combined.merge(extras)
    for g in GLYPHS:
        item = full["external_form_and_probe_contributions"].get("kanji/"+g)
        if item is None:
            if extras.value(g) != ZERO:
                raise ValueError("External coverage omits a target glyph")
        elif item != {"fineweb2": stats.value(g), "external": extras.value(g), "combined": combined.value(g)}:
            raise ValueError("Published external contribution differs")
    check_gaps(combined, full["combined"])
    return {"scope":"complete_assembly", "inventory_sha256":digest(inventory), "coverage_report_sha256":digest(report),
            "web":verified, "external":companion, "combined":combined.report()}


def controls(state):
    from explain_matched_precision_losses import NeverFlag
    q4 = state/"candidate-04-polished/candidates"
    q5 = state/"candidate-05-precision/candidates"
    campaign, q4_id = audit.policy(q4)
    precise, q5_id = audit.policy(q5)
    if q5_id != POLICY or q4_id != precision_policy.PARENT or precise["base_policy"] != q4_id:
        raise ValueError("Controls require original Q4 and Q5")
    counts = Counter()
    def compare(shard, group, row, record, selected, centers):
        with manifest.ShardManifest(q5, shard, q5_id, readonly=True) as db:
            geo, entries = audit.block(db, group.number)
        if geo != group:
            raise ValueError("Child geometry differs")
        saved = [e for e in entries if e.row == row]
        actual = precision_policy.load(precise, state/"models/rinna-gpt2-xsmall-int8")
        if actual.choose(record, selected) != saved:
            raise ValueError("Archived decision differs from saved whole page")
        no_fluency = precision_policy.PrecisionPolicy(NeverFlag()).choose(record, selected)
        held = actual.privacy_hold(record["text"])
        for entry,center in zip(selected,centers,strict=True):
            for _ in occurrences(center):
                if entry in saved:
                    reason = "retained"
                elif held:
                    reason = "q5_privacy_hold"
                elif entry in no_fluency:
                    reason = "q5_fluency_flag"
                else:
                    reason = "q5_other_registered_exclusion"
                counts[reason] += 1
    results = {}
    for label, path, config, policy, length, cache_key, expected_hash in (
            ("q5_first_twelve",q5,precise,q5_id,12,OLD,LOGICAL), ("q4_first_three",q4,campaign,q4_id,3,Q4_PLAN,Q4_LOGICAL)):
        summaries = []
        for shard in source.shards()[:length]:
            receipt = json.loads((path/"provenance"/f"{shard.number:03d}.json").read_bytes())["refined"]
            with manifest.ShardManifest(path,shard,policy,readonly=True) as db:
                if receipt != db.summary(frame=manifest.expected_frame(config,shard)):
                    raise ValueError("Published shard no longer matches its manifest")
            summaries.append(receipt)
        if digest([s["logical_sha256"] for s in summaries]) != expected_hash:
            raise ValueError("Controls have different completed inventories")
        _, results[label] = web(path, state/"coverage", cache_key, policy, summaries,
                                observer=compare if label == "q4_first_three" else None)
    return {"scope":"two_checked_partial_inventories", **results, "q4_glyph_occurrence_outcome_at_q5":dict(counts)}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    subs = cli.add_subparsers(dest="mode",required=True)
    p = subs.add_parser("final")
    p.add_argument("directory",type=Path)
    p.add_argument("--checkpoints",type=Path,required=True)
    p.add_argument("--coverage-report",type=Path,required=True)
    c = subs.add_parser("controls")
    c.add_argument("state",type=Path)
    for sub in (p,c):
        sub.add_argument("--output",type=Path,required=True)
    a = cli.parse_args()
    result = final(a.directory,a.checkpoints,a.coverage_report) if a.mode=="final" else controls(a.state)
    result.update(source=source.REVISION, minimum_reference_samples=5,
                  explicit_name_spellings=["武鉉","世鉉"], explicit_handle_expressions=list(EXACT_HANDLE),
                  same_center_vessel_cues=list(VESSEL_CUES), specified_okurigana=study.OKURIGANA.pattern,
                  notes=["A glyph occurrence has one pattern category. Document and site support can overlap among categories.",
                         "A vessel cue can refer to something else in the same selected center. Unclassified occurrences may have a vessel or name use."])
    manifest._publish(a.output, json.dumps(result,ensure_ascii=False,sort_keys=True,indent=2).encode()+b"\n")
