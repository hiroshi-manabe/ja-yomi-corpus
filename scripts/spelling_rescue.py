"""Search pinned source blocks for meaningful longer forms behind scarce BCCWJ character pairs."""

import argparse
import hashlib
import json
import random
import re
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import collect_selection as collect
import passage_methods
import privacy_context
import source_qualification
import source_snapshot as source
from strict_selection import strict_reasons


FORMS = ("ムシャラフ", "野中広務", "山地災害", "河川情報", "警戒避難", "牛海綿状脳症", "交渉再開", "一九六一", "六倍")
TERMS = re.compile("|".join(FORMS))
SEED = 20261119621


def scan(shard):
    # One group independently chosen from the baseline survey, in addition to its known group.
    import pyarrow.compute as pc
    first, = collect.frame_groups(shard, collect.SEED, 1000000)
    gen = random.Random(f"forms:{source.REVISION}:{SEED}:{shard.number}")
    second = gen.randrange(shard.groups-1)
    if second >= first:
        second += 1
    counts = Counter()
    found = []
    with source.open_shard(shard, read_ahead=0) as reader:
        for group in (first, second):
            for row, rec in reader.rows(group, columns=("text",), text_mask=lambda x:pc.match_substring_regex(x,TERMS.pattern)):
                counts['documents'] += 1
                if not rec:
                    continue
                text = rec['text']
                terms = set(TERMS.findall(text))
                counts.update('raw/'+term for term in terms)
                if not source_qualification.qualifies_source(text):
                    continue
                parts = list(passage_methods.source_fragments(text))
                if privacy_context.withheld_fragment_indices(text,parts):
                    continue
                counts.update('public/'+term for term in terms)
                if len(text)>8000:
                    continue
                seen = set()
                for i,p in enumerate(parts):
                    if not (15 <= len(p.text) <= 140 and p.text.endswith(('。','。」','？','！')) and not strict_reasons(p.text)):
                        continue
                    for term in set(TERMS.findall(p.text)) - seen:
                        if term=='六倍' and not re.search("[一-龯ぁ-ゖ]",p.text.replace('六倍','')):
                            continue
                        rank = hashlib.sha256(f"{SEED}:{row}:{p.start}".encode()).digest()
                        found.append((term,rank,row,p.start,p.end,p.text[:140]))
                        seen.add(term)
    return counts,found


def run(show):
    counts = Counter()
    ranked = defaultdict(list)
    with ThreadPoolExecutor(max_workers=5) as pool:
        for c,hits in pool.map(scan,source.shards()):
            counts.update(c)
            for k,rank,r,a,b,t in hits:
                ranked[k].append((rank,r,a,b,t))
    if show:
        for term in FORMS:
            print(term,flush=True)
            for _,row,a,b,t in sorted(ranked[term])[:4]:
                print(json.dumps([row,a,b,t],ensure_ascii=False),flush=True)
    return {"revision":source.REVISION,"seed":SEED,"counts":dict(sorted(counts.items())),
            "public_compact_candidates":{k:len(ranked[k]) for k in FORMS}}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--show', action='store_true',help='Display bounded candidate sentences locally for adjudication')
    p.add_argument('--output',type=Path)
    args=p.parse_args()
    result=run(args.show)
    if args.output:
        args.output.write_text(json.dumps(result,indent=2,ensure_ascii=False)+'\n')
    print(json.dumps(result['public_compact_candidates'],ensure_ascii=False))
