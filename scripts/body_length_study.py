"""Evaluate source length ceilings on matched source rows, after reproducible document cap three."""

import argparse
import concurrent.futures
import hashlib
import json
import random
import statistics
from collections import Counter
from pathlib import Path
from urllib.parse import urlsplit

import body_length
from body_selection_study import has_end
from collect_selection import _cap_spans
from compare_selection import spellings
from fineweb_pilot import REVISION
from privacy_context import withheld_fragment_indices
from review_selection_sample import audit_frame
from selection_manifest import text_digest
from source_snapshot import selected_rows

FRAME = 20261119461
DRAW = 20261119462
CAP_SEED = 2026111927


def source_data():
    rows = audit_frame(FRAME, 24, 32)
    with concurrent.futures.ThreadPoolExecutor(4) as workers:
        pieces = [rows[i:i+32] for i in range(0,len(rows),32)]
        return dict(pair for group in workers.map(lambda ids:list(selected_rows(ids,columns=("url","text"))),pieces)
                    for pair in group)


def length_profile(values):
    return {"median": statistics.median(values) if values else None,
            "mean": round(statistics.mean(values),1) if values else None}


def collect(records):
    details, selected, state = {}, {}, {}
    sources = {}
    domains = {}
    types = {}
    rows = sorted(records)
    for row in rows:
        record = records[row]
        text = record["text"]
        parts, masks = body_length.evaluate_document(text)
        hidden = withheld_fragment_indices(text,parts)
        details[row] = parts,set(range(len(parts))) - hidden
        sources[row] = (len(parts),len(text))
        domains[row] = urlsplit(record["url"]).hostname or ""
        for mode in ("guarded","length35","length50","length80"):
            ids = sorted(masks[mode])
            spans = set(_cap_spans(row,[(parts[i].start,parts[i].end) for i in ids],3,CAP_SEED))
            chosen = [i for i in ids if (parts[i].start,parts[i].end) in spans]
            entry = state.setdefault(mode,Counter())
            entry["eligible_uncapped"] += len(ids)
            entry["cap3"] += len(chosen)
            entry["unpunctuated"] += sum(not has_end(parts[i].text) for i in chosen)
            entry["recovered_technical"] += len(set(chosen) & masks["recovery_technical"])
            entry["recovered_informal"] += len(set(chosen) & masks["recovery_informal"])
            entry["recovered_dialogue"] += len(set(chosen) & masks["recovery_dialogue"])
            for i in chosen:
                selected.setdefault(mode,[]).append((row,i))
            counts = types.setdefault(mode,[Counter() for _ in range(3)])
            per_doc = [set() for _ in range(3)]
            for i in chosen:
                for bin_,v in zip(per_doc,spellings(parts[i].text)):
                    bin_.update(v)
            for a,b in zip(counts,per_doc):
                a.update(b)
    for mode,ids in selected.items():
        used = sorted({r for r,i in ids})
        state[mode]["documents"] = len(used)
        state[mode]["hosts"] = len({domains[r] for r in used})
        state[mode]["source_fragments_per_document"] = length_profile([sources[r][0] for r in used])
        state[mode]["source_characters_per_document"] = length_profile([sources[r][1] for r in used])
        state[mode]["spelling_support"] = {name: {"all_types":len(c),
            "reference_supported_types": sum(v>=3 for v in old.values()),
            "represented_supported_types": sum(v>=3 and w in c for w,v in old.items())}
            for name,old,c in zip(("kanji","pairs","katakana"),types["guarded"],types[mode])}
    ranked = selected["guarded"].copy()
    random.Random(DRAW).shuffle(ranked)
    graded = {name:set(ids) for name,ids in selected.items()}
    samples = {name:[x for x in ranked if x in eligible][:80] for name,eligible in graded.items()}
    # All ceilings use the same randomized ranks. Review an occurrence once across overlapping draws.
    union = set().union(*samples.values())
    review = [x for x in ranked if x in union]
    eligible_long = [x for x in ranked if sources[x[0]][0]>35]
    longer = sorted(eligible_long, key=lambda p: hashlib.sha256(f"{DRAW}:supplement:{p}".encode()).digest())
    covered_hosts, supplemental = set(), []
    for row,i in longer:
        if domains[row] in covered_hosts:
            continue
        supplemental.append((row,i))
        covered_hosts.add(domains[row])
        if len(supplemental)==36:
            break
    num = len(records)
    info = {"source_revision":REVISION, "policy_sha256":hashlib.sha256(Path(body_length.__file__).read_bytes()).hexdigest(),
            "seed":FRAME,"draw":DRAW,"cap_seed":CAP_SEED,"source_rows":num,"source_hosts":len(set(domains.values())),
            "source_fragments_per_document":length_profile([s[0] for s in sources.values()]),
            "source_characters_per_document":length_profile([s[1] for s in sources.values()]),
            "methods":state,"sample_size":{k:len(v) for k,v in samples.items()},
            "distinct_sample_rows":{k:len({r for r,i in v}) for k,v in samples.items()},
            "distinct_sample_hosts":{k:len({domains[r] for r,i in v}) for k,v in samples.items()},
            "unique_reviewed_retained":len(review)}
    return info,details,sources,selected,samples,review,supplemental


def show(details, obs, first=0, last=None):
    for k,(row,i) in enumerate(obs[first:last],first+1):
        parts,public = details[row]
        assert i in public
        a = parts[i-1].text[-25:] if i-1 in public else ""
        b = parts[i+1].text[:25] if i+1 in public else ""
        print(k,json.dumps([a,parts[i].text,b],ensure_ascii=False))


def write_reviews(info,details,sources,selections,samples,review,supp,labels,supp_labels):
    assert len(labels)==len(review) and len(supp_labels)==len(supp)
    by_id = dict(zip(review,labels))
    def receipt(item, verdict):
        if verdict=="privacy":
            return {"verdict":verdict}
        r,i = item
        p = details[r][0][i]
        return {"verdict":verdict,"id_sha256":hashlib.sha256(
            f"{REVISION}:{r}:{p.start}:{p.end}:".encode()+p.text.encode()).hexdigest()}
    info["review"] = [receipt(pos,label) for pos,label in zip(review,labels)]
    info["long_review"] = [receipt(pos,label) for pos,label in zip(supp,supp_labels)]
    info["verdicts"] = {m:dict(Counter(by_id[item] for item in vals)) for m,vals in samples.items()}
    # Demonstrate exact recovery from longer sources for forms missing from length35.
    present = [set() for _ in range(3)]
    for r,i in selections["length35"]:
        for s,f in zip(present,spellings(details[r][0][i].text)):
            s.update(f)
    recovered = []
    for (r,i),verdict in zip(supp,supp_labels):
        if verdict!="usable":
            continue
        p=details[r][0][i]
        additions=[f-s for f,s in zip(spellings(p.text),present)]
        if not any(additions):
            continue
        rc={"row":r,"start":p.start,"end":p.end,"digest":text_digest(p.text).hex(),"verdict":"usable"}
        eligible={j for rr,j in selections["guarded"] if rr==r}
        assert body_length.validated_supplements(details[r][0],eligible,[rc])=={i}
        rc.update(original_fragments=sources[r][0],new_types=dict(zip(("kanji","pairs","katakana"),map(len,additions))))
        recovered.append(rc)
        for s,f in zip(present,additions):
            s.update(f)
    info["verified_long_candidates_with_missing_forms"]=recovered


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--show",choices=("retained","long"))
    p.add_argument("--review",type=Path)
    args=p.parse_args()
    v=collect(source_data())
    info,details,sources,selected,samples,review,supp=v
    if args.show:
        show(details,review if args.show=="retained" else supp)
    if args.review:
        ref=json.loads(args.review.read_bytes())
        write_reviews(*v,[x["verdict"] for x in ref["review"]],[x["verdict"] for x in ref["long_review"]])
        if info!=ref:
            raise ValueError("Independent source replay differs from recorded coverage or review")
    print(json.dumps(info["methods"],ensure_ascii=False))


if __name__=="__main__":
    main()
