"""Draw actual selected contexts containing common commercial or web vocabulary."""
import argparse
import hashlib
import json
import random
import re
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from itertools import groupby
from pathlib import Path

import passage_methods
import privacy_context
import selection_manifest as manifest
import source_snapshot as source

SEED = 20261119681
CUES = {"sales_words": re.compile("商品|紹介|購入|お客(?:さま|様)"),
        "web_words": re.compile("サイト|サービス")}


def rank(*items):
    return hashlib.sha256(":".join(map(str,(SEED,*items))).encode()).hexdigest()


def scan(directory, policy, settings, shard):
    counts = Counter()
    pools = defaultdict(list)
    with manifest.ShardManifest(directory, shard, policy, readonly=True) as inventory:
        inventory.summary(frame=manifest.expected_frame(settings, shard))
        groups = [(g, entries) for g,entries,_ in inventory.blocks() if entries]
    random.Random(rank("groups",shard.number)).shuffle(groups)
    with source.open_shard(shard, read_ahead=0) as reader:
        for g, entries in groups[:2]:
            if g != reader.groups[g.number]:
                raise ValueError("Unexpected source geometry")
            wanted = {row:list(es) for row,es in groupby(entries,key=lambda e:e.row)}
            for row,record in reader.rows(g.number,columns=("text",)):
                items = wanted.pop(row, [])
                text = record["text"]
                hits = []
                for entry in items:
                    surface = entry.recover(text)
                    counts["selected"] += 1
                    categories = [k for k,pattern in CUES.items() if pattern.search(surface)]
                    if categories:
                        hits.append((entry,categories))
                if not hits:
                    continue
                parts = list(passage_methods.source_fragments(text))
                hidden = privacy_context.withheld_fragment_indices(text,parts)
                pos = {(p.start,p.end):i for i,p in enumerate(parts)}
                for entry,categories in hits:
                    i = pos[(entry.start,entry.end)]
                    if i in hidden:
                        raise ValueError("Unexpected withheld selected center")
                    bounds = range(max(0,i-1),min(len(parts),i+2))
                    context = [("[withheld]" if j in hidden else parts[j].text[:170]) for j in bounds]
                    center = i-max(0,i-1)
                    for k in categories:
                        counts[k] += 1
                        token = rank(k,row,entry.start,entry.end)
                        pools[k].append((token,center,context,row,entry.start,entry.end))
            if wanted:
                raise ValueError("A selected source row was missing")
    return counts,pools


def draw(directory, shard_numbers, count):
    settings = json.loads((directory/"policy.json").read_bytes())
    policy = hashlib.sha256(manifest.canonical(settings)).hexdigest()
    counts = Counter()
    pools = defaultdict(list)
    with ThreadPoolExecutor(max_workers=4) as workers:
        jobs = [workers.submit(scan,directory,policy,settings,source.shards()[n]) for n in shard_numbers]
        for job in jobs:
            local,found = job.result()
            counts.update(local)
            for k,items in found.items():
                pools[k].extend(items)
    panels = {k:sorted(items)[:count] for k,items in pools.items()}
    result = {"source":source.REVISION, "policy":policy, "shards":list(shard_numbers), "seed":SEED, "counts":dict(counts),
              "panel_order_sha256":{k:hashlib.sha256(manifest.canonical([x[0] for x in group])).hexdigest()
                                    for k,group in panels.items()}}
    return result, panels


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory",type=Path)
    parser.add_argument("--shards",default="0:6",help="Half-open range of completed source shards")
    parser.add_argument("--count",type=int,default=12)
    parser.add_argument("--show",action="store_true")
    args = parser.parse_args()
    a,b = map(int,args.shards.split(":"))
    if not 0<=a<b<=len(source.shards()) or args.count<1:
        parser.error("Use a valid shard range and positive sample size")
    result, panels = draw(args.directory,range(a,b),args.count)
    print(json.dumps(result,ensure_ascii=False),flush=True)
    if args.show:
        for k,items in panels.items():
            for n,(_,center,context,*_) in enumerate(items,1):
                print(json.dumps([k,n,center,context],ensure_ascii=False),flush=True)
