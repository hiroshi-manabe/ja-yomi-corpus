"""Check the exact predictive losses and latency on complete held-out Japanese web pages."""
import argparse
import hashlib
import json
import random
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import fluency_gate as fluency
import correspondence_review
import projected_lm
import selection_manifest as manifest
import source_snapshot as source


SEED = 20261119703
SHARDS = (0,3,5,8,11,14,17,19)


def get_cases(directory, settings, shard):
    rng = random.Random(f"projection:{SEED}:{shard.number}")
    with manifest.ShardManifest(directory,shard,hashlib.sha256(manifest.canonical(settings)).hexdigest(),readonly=True) as saved:
        saved.summary(frame=manifest.expected_frame(settings,shard))
        groups=[(g,entries) for g,entries,_ in saved.blocks() if entries]
    group,entries = rng.choice(groups)
    by_row={}
    for e in entries:
        by_row.setdefault(e.row,[]).append(e)
    pool=[]
    with source.open_shard(shard,read_ahead=0) as reader:
        if reader.groups[group.number] != group:
            raise ValueError("Source group differs")
        for r,doc in reader.rows(group.number, columns=("text",)):
            wanted=by_row.pop(r,[])
            if not wanted:
                continue
            for e in wanted:
                e.recover(doc["text"])
            lines=fluency.candidate_lines(doc["text"])
            if lines and not correspondence_review.referrals(doc["text"]):
                rank=hashlib.sha256(f"{SEED}:{r}".encode()).hexdigest()
                pool.append((rank,lines))
    if by_row:
        raise ValueError("Missing source row")
    return [lines for _,lines in sorted(pool)[:8]]


def evaluate(directory, model_directory):
    settings=json.loads((directory/"policy.json").read_bytes())
    with ThreadPoolExecutor(max_workers=4) as workers:
        groups=list(workers.map(lambda n:get_cases(directory,settings,source.shards()[n]),SHARDS))
    models=(fluency.LanguageModel(model_directory),projected_lm.ProjectedModel(model_directory))
    cases=[]; max_loss=0; max_median=0; changed=0; times=[0.,0.]
    for lines in (item for group in groups for item in group):
        pairs=fluency.context_pairs(lines,models[0].tokenizer)
        if len(pairs)>=2: cases.append(pairs)
    for n,pairs in enumerate(cases):
        sequences=[]; starts=[]; widths=[]
        for real,other,center in pairs:
            for prefix in (real,other):
                sequences.append([models[0].bos]+prefix+center)
                starts.append(len(prefix)); widths.append(min(len(center),8))
        outputs=[None,None]
        for i in ((0,1) if n%2==0 else (1,0)):
            begin=time.monotonic()
            outputs[i]=models[i].losses_at(sequences,starts,widths)
            times[i]+=time.monotonic()-begin
        x,y=outputs
        max_loss=max(max_loss, max(float(np.max(np.abs(a-b))) for a,b in zip(x,y,strict=True)))
        med=[float(np.median([float((v[i+1]-v[i]).mean()) for i in range(0,len(v),2)])) for v in outputs]
        max_median=max(max_median,abs(med[0]-med[1]))
        changed+=int(fluency.decision(med[0])!=fluency.decision(med[1]))
    return {"source":source.REVISION,"input_policy":hashlib.sha256(manifest.canonical(settings)).hexdigest(),"shards":SHARDS,
            "seed":SEED, "full_original_input":True,"pages":len(cases),"decisions_changed":changed,
            "max_token_loss_difference":max_loss,"max_median_difference":max_median,
            "seconds_reference":round(times[0],3),"seconds_projected":round(times[1],3)}


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("selection",type=Path);p.add_argument("model_directory",type=Path)
    p.add_argument("--output",type=Path)
    a=p.parse_args()
    result=evaluate(a.selection,a.model_directory)
    if a.output:
        manifest._publish(a.output,manifest.canonical(result)+b"\n")
    print(json.dumps(result))
