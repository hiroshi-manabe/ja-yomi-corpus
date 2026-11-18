"""Find supplementary complete final-っ utterances within existing research reservations."""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import re
from urllib.parse import urlsplit

import assemble_selection
import audit_colloquial_spellings as spelling
import audit_final_selection as audit
import line_wrap_profile
import precision_policy
import privacy_screen
from projected_parquet import ProjectedShardReader
import refine_selection
import register_audit
import selection_manifest as manifest
import source_snapshot as source
import surface_polish
import tutoring_reuse


DOCS = Path(__file__).resolve().parents[1] / "docs"
EARLIER = ("genre-supplements", "qualified-topic-supplements", "spelling-supplements", "colloquial-ending-candidates")
SEED = "supplement-terminal-tsu-20261119-v1"
FORM = "small_tsu_at_end"
OUT = DOCS / "additional-terminal-tsu-candidates.json"
REPORT = DOCS / "additional-terminal-tsu-review.json"
KANJI = re.compile(r"[一-龯々]")
JAPANESE = re.compile(r"[ぁ-ゖァ-ヶ一-龯々]")
MAX_SOURCE = 2400


def fingerprint(data):
    return hashlib.sha256(data.encode("utf-8")).hexdigest()


def collect_shard(task):
    state, q4_hash, q5_hash, settings, shard_num, groups, excluded_sites = task
    shard = source.shards()[shard_num]
    q4 = state/"candidate-04-polished/candidates"
    q5 = state/"candidate-05-precision/candidates"
    privacy = precision_policy.PrecisionPolicy(None)
    registry = tutoring_reuse.load_registry()
    totals = Counter()
    items = []
    with (ProjectedShardReader(shard) as reader, manifest.ShardManifest(q4,shard,q4_hash,readonly=True) as before,
          manifest.ShardManifest(q5,shard,q5_hash,readonly=True) as after):
        for group, rows in groups:
            if group != reader.groups[group.number] or group.number == audit.frame_group(shard,settings,final=True)[0]:
                raise ValueError("Unexpected source geometry")
            _, old = audit.block(before,group.number)
            _, kept = audit.block(after,group.number)
            recorded = {e.row for e in old}
            current = set(kept)
            totals["reserved_rows"] += len(rows)
            for row,rec in reader.rows(group.number,("text","url")):
                if row not in rows or row not in recorded:
                    continue
                totals["rows_with_polished_witness"] += 1
                text = rec["text"]
                host = urlsplit(rec["url"]).hostname
                if not host or not text or len(text) > MAX_SOURCE:
                    continue
                site = fingerprint(register_audit.name_of_site(host))
                if site in excluded_sites:
                    continue
                if (not audit.allowed_source(text,settings) or privacy.privacy_hold(text)
                        or privacy_screen.private_spans(text) or refine_selection.final_source_hold(text)):
                    continue
                parts, hidden = audit.evidence(rec)
                if hidden or refine_selection.reviewed_campaign(rec["url"],parts,hidden):
                    continue
                candidates = [(i,p) for i,p in enumerate(parts) if FORM in spelling.labels(p.text)]
                if not candidates:
                    continue
                totals["short_cleared_pages_with_form_at_new_site"] += 1
                reasons=surface_polish.reasons(text,parts,hidden)
                locality=tutoring_reuse.matched_spans(rec,registry)
                for index,part in candidates:
                    totals["source_matches"] += 1
                    e=manifest.Entry.from_text(row,part.start,part.end,text)
                    if (e in current or (e.start,e.end) in locality or line_wrap_profile.flags(parts,hidden,index,text)
                            or reasons.get(index,set()) & surface_polish.SELECTED_REASONS):
                        totals["already_selected_or_rejected_by_occurrence_checks"] += 1
                        continue
                    rank=hashlib.sha256(manifest.canonical([SEED,source.REVISION,row,e.start,e.end])).hexdigest()
                    mixed=bool(KANJI.search(part.text)) and len(JAPANESE.findall(part.text))>=5
                    items.append((not mixed,rank,site,e,rec,parts,index))
    return totals,items


def candidates(state):
    q4 = state/"candidate-04-polished/candidates"
    q5 = state/"candidate-05-precision/candidates"
    _,parent=audit.policy(q4)
    settings,policy=audit.policy(q5)
    if (policy!=spelling.pre.PRECISION or settings["base_policy"]!=parent
            or settings["rules_sha256"]!=precision_policy.rule_hashes()):
        raise ValueError("Unexpected upstream policies")
    earlier=[json.loads((DOCS/(name+".json")).read_bytes()) for name in EARLIER]
    excluded={e["source_site_sha256"] for d in earlier for e in d["entries"]}
    by_shard=defaultdict(list)
    seen=set()
    for cohort in ("primary","additional"):
        for n, groups in spelling.geometry_for(cohort,q5,settings,policy).items():
            for geo,rows in groups:
                if seen & rows:
                    raise ValueError("Overlapping pre-reserved cohorts")
                seen.update(rows)
                by_shard[n].append((geo,rows))
    if len(seen)!=11104:
        raise ValueError("Unexpected reserved population")
    tasks=[(state,parent,policy,settings,n,groups,excluded) for n,groups in sorted(by_shard.items())]
    counts=Counter()
    collected=[]
    with ThreadPoolExecutor(max_workers=2) as pool:
        for total,items in pool.map(collect_shard,tasks):
            counts.update(total)
            collected.extend(items)
    counts["eligible_prior_sites_excluded"]=len(excluded)
    counts["eligible_endings_before_precision_and_review"]=len(collected)
    counts["new_sites_before_precision_and_review"]=len({v[2] for v in collected})
    return settings,earlier,counts,sorted(collected,key=lambda v:v[:2])


def review(state):
    settings,earlier,counts,items=candidates(state)
    chooser=precision_policy.load(settings,state/"models/rinna-gpt2-xsmall-int8")
    accepted=[]
    sites=set()
    rejected=Counter()
    labels=[]
    for _,_,site,e,rec,parts,i in items:
        if site in sites:
            counts["already_represented_site_skipped"]+=1
            continue
        if chooser.choose(rec,[e])!=[e]:
            counts["precision_rejected_before_review"]+=1
            continue
        center=e.recover(rec["text"])
        print("CANDIDATE",len(labels)+1,"center:",center,flush=True)
        print("SOURCE",rec["text"],"END SOURCE",sep="\n",flush=True)
        decision=json.loads(input("REVIEW JSON> "))
        if decision.get("reject") in ("boundary","label","context","repetitive","privacy","malformed","generic","other"):
            reason=decision["reject"]
            rejected[reason]+=1
            labels.append(reason)
        else:
            if set(decision)!={"reason","whole_source_purpose"} or any(not isinstance(v,str) or not v.strip() for v in decision.values()):
                raise ValueError("Provide an accepted coverage reason and whole-source assessment, or reject the occurrence")
            accepted.append(dict(row=e.row,start=e.start,end=e.end,digest=e.digest.hex(),
                                 whole_source_review="accepted",whole_source_sha256=fingerprint(rec["text"]),
                                 source_site_sha256=site,automatic_source_qualified=True,spoken_ending=FORM,**decision))
            sites.add(site)
            labels.append("accepted")
        if len(accepted)>=8 or len(labels)>=45:
            break
    evidence={"revision":source.REVISION,"whole_source_review_rules":earlier[0]["whole_source_review_rules"],
              "entries":sorted(accepted,key=lambda item:(item["row"],item["start"],item["end"]))}
    # Rankings of rejected rows are deliberately absent from the permanent record.
    report={"source":source.REVISION,"policy":spelling.pre.PRECISION,"seed":SEED,"source_character_limit":MAX_SOURCE,
            "counts":dict(counts),"reviewed":len(labels),"accepted":len(accepted),"sites":len(sites),"rejection_counts":dict(rejected),
            "excluded_collection_sha256":{n:hashlib.sha256((DOCS/(n+".json")).read_bytes()).hexdigest() for n in EARLIER}}
    for path,data in ((OUT,evidence),(REPORT,report)):
        manifest._publish(path,(json.dumps(data,ensure_ascii=False,sort_keys=True,indent=2)+"\n").encode())
    print("SUMMARY",json.dumps(report),flush=True)


def verify(state):
    import line_wrap_mask
    q5=state/"candidate-05-precision/candidates"
    settings,policy=audit.policy(q5)
    if policy!=spelling.pre.PRECISION:
        raise ValueError("Unexpected precision policy")
    evidence=json.loads(OUT.read_bytes())
    cases=evidence["entries"]
    existing=assemble_selection.load_supplements([DOCS/(name+".json") for name in EARLIER])
    sites={e["source_site_sha256"] for e in cases}
    previous={e["source_site_sha256"] for e in existing["entries"]}
    if len(sites)!=len(cases) or not sites.isdisjoint(previous):
        raise ValueError("Expected new distinct source sites")
    reserved=set()
    for cohort in ("primary","additional"):
        geometry=spelling.geometry_for(cohort,q5,settings,policy)
        for groups in geometry.values():
            for _,rows in groups:
                reserved.update(rows)
    by_row={e["row"]:e for e in cases}
    if len(by_row)!=len(cases) or not by_row.keys()<=reserved:
        raise ValueError("Unexpected review sources")
    forms=Counter()
    for row,record in source.selected_rows(by_row,("text",)):
        item=by_row[row]
        entry=manifest.Entry.from_text(row,item["start"],item["end"],record["text"])
        text=entry.recover(record["text"])
        if (entry.digest.hex()!=item["digest"] or item["spoken_ending"]!=FORM
                or FORM not in spelling.labels(text) or len(record["text"])>MAX_SOURCE):
            raise ValueError("Actual occurrence differs from registered final form")
        forms["mixed_kanji_centers"]+=bool(KANJI.search(text))
        forms["occurrences"]+=1
    located,_=assemble_selection._resolve_supplements(
        OUT,q5,policy,model_directory=state/"models/rinna-gpt2-xsmall-int8",
        boundary_flags=line_wrap_mask.flags,locality_rules=tutoring_reuse.load_registry())
    for (n,g),entries in located.items():
        with manifest.ShardManifest(q5,source.shards()[n],policy,readonly=True) as saved:
            _,retained=audit.block(saved,g)
            if set(entries)&set(retained):
                raise ValueError("Additions duplicate baseline Q5 occurrences")
    if forms["occurrences"]!=len(cases) or sum(map(len,located.values()))!=len(cases):
        raise ValueError("Incomplete supplemental verification")
    return {"revision":source.REVISION,"policy":policy,"sites":len(sites),"earlier_entries":len(existing["entries"]),
            "evidence_sha256":hashlib.sha256(manifest.canonical(evidence)).hexdigest(),
            **dict(forms),"checked_in_assembly":len(cases),"baseline_q5_matches":0}


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("state",type=Path)
    parser.add_argument("--verify",action="store_true",help="Replay all registered accepted sources through precise assembly eligibility")
    args=parser.parse_args()
    if args.verify:
        print(json.dumps(verify(args.state),sort_keys=True,indent=2))
    else:
        review(args.state)
