"""Collect private review leads for Japanese spam families from pinned FineWeb2."""

import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from difflib import SequenceMatcher
import gzip
import hashlib
from itertools import islice
import json
from pathlib import Path
import random
import re
from urllib.parse import urlsplit

from projected_parquet import ProjectedShardReader
from selection_manifest import _publish
from source_snapshot import REVISION, shards
from word_salad_filter import _normalized_reason, normalize


SENTENCE = re.compile(r"[^。！？!?\n\r]{12,245}[。！？!?]")
KANA = re.compile(r"[ぁ-ゖ]")
TYPO = re.compile(r"しますします|したのの|のをを|のでを|[�\u25a1]{2,}|(?:\b\d{4}\s*年\s*(?:1[3-9]|[2-9][0-9])\s*月)")
SLOT = re.compile(r"https?://[^\s]+|[0-9]+(?:[,.][0-9]+)*(?:[年月日円件名個駅号%]|(?=\b))|[A-Z][A-Z0-9-]*\d[A-Z0-9-]*|[「『][^」』]{2,24}[」』]")
PITCH = re.compile(r"おすすめ|口コミ|ランキング|相場|お得|ご案内|受付中|無料|公式|送料無料|評判|最安|近く|店舗|購入|求人")


def inspect(row, record, seed):
    text, url = record["text"], record.get("url") or ""
    try:
        parsed = urlsplit(url)
        host = parsed.hostname
    except ValueError:
        return None
    if not host:
        return None
    parts = [m for m in SENTENCE.finditer(text) if len(KANA.findall(m[0])) >= 4]
    if not parts:
        return None
    rng = random.Random(f"{seed}:{row}")
    # Include the opening, the middle and the tail even on long pages.
    indices = {0, min(1, len(parts)-1), len(parts)//2, len(parts)-1}
    indices.update(rng.sample(range(len(parts)), min(5, len(parts))))
    pitches = [i for i, m in enumerate(parts[:25]) if i not in indices and PITCH.search(m[0])]
    indices.update(pitches[:23-len(indices)])
    spans = [(parts[i].start(), parts[i][0]) for i in sorted(indices)]
    normalized = normalize(text)
    anomaly = []
    for match in islice(TYPO.finditer(normalized), 3):
        anomaly.append(normalized[max(0, match.start()-84):match.end()+84])
    for m in parts:
        t = m[0]
        if len(t) >= 125 and t.count("、") >= 8:
            anomaly.append(text[max(0,m.start()-50):m.end()+30])
            break
        if len(t) < 55:
            continue
        grams = Counter(t[i:i+5] for i in range(len(t)-4))
        if max(grams.values(), default=0) >= 5:
            anomaly.append(text[max(0,m.start()-40):m.end()+30])
            break
    if not anomaly and rng.randrange(20) == 0:
        m = parts[rng.randrange(len(parts))]
        anomaly.append(text[max(0,m.start()-110):m.end()+110])
        lane = "blind"
    else:
        lane = "anomaly" if anomaly else None
    source_key = hashlib.sha256(f"{parsed.netloc.lower()}\0{parsed.path}\0{parsed.query}".encode()).hexdigest()
    return dict(row=row, host=host, path=parsed.path, source_key=source_key,
                spans=spans, lane=lane, excerpts=anomaly, existing=_normalized_reason(normalized))


def collect_group(job):
    number, group, seed, width, output = job
    dest = output / f"{number:03}-{group:04}.json.gz"
    shard = shards()[number]
    if dest.exists():
        return
    with ProjectedShardReader(shard) as reader:
        records = list(reader.rows(group,columns=("text","url")))
    if width:
        records = random.Random(f"{seed}:{number}:{group}").sample(records, min(width, len(records)))
    rows = [item for row, rec in records if (item := inspect(row, rec, seed)) is not None]
    payload = {"revision": REVISION, "visited":len(records),"pages":rows}
    _publish(dest,gzip.compress(json.dumps(payload,ensure_ascii=False).encode(),mtime=0))


def source_pairs(rows, *, broad=False, target_rows=None):
    index = defaultdict(list)
    pairs = {}
    for page in rows:
        for offset, original in page["spans"]:
            t = "".join(normalize(original).split())
            if not 32 <= len(t) <= 245:
                continue
            shape = SLOT.sub("§", t)
            keys = [("ends", t[:12], t[-12:])]
            if shape != t:
                keys.append(("masked", shape))
            if broad and len(t) >= 55:
                # A variable at one end can hide an otherwise unchanged long passage.
                keys.extend((("head", t[:25]), ("tail", t[-25:])))
            for key in keys:
                bucket = index[key]
                if len(bucket) >= 28 and target_rows is None:
                    continue
                for older, prev_offset, prev, p in bucket:
                    if target_rows is not None and page["row"] not in target_rows:
                        break
                    if (older["row"] == page["row"] or t == p
                            or page.get("source_key") and page["source_key"] == older.get("source_key")):
                        continue
                    diff = SequenceMatcher(None,p,t,autojunk=False)
                    if diff.quick_ratio() < .68 or diff.ratio() < .70:
                        continue
                    edits = [(p[a:b],t[c:d]) for label,a,b,c,d in diff.get_opcodes() if label != "equal"]
                    if not edits or len(edits) > 8 or any(max(len(a),len(b)) > 26 for a,b in edits):
                        continue
                    if not any(len(a)>=2 and len(b)>=2 for a,b in edits):
                        continue
                    k = older["row"],page["row"]
                    item = pairs.setdefault(k, {"a":{x:older[x] for x in ("row","host","path")},
                                                "b":{x:page[x] for x in ("row","host","path")}, "witnesses":[]})
                    witness = [prev_offset,offset,prev,original,edits]
                    if len(item["witnesses"]) < 8 and not any(
                            (w[2],w[3]) == (prev,original) for w in item["witnesses"]):
                        item["witnesses"].append(witness)
                if len(bucket) < 28:
                    bucket.append((page,offset,original,t))
    return sorted(pairs.values(),key=lambda p:(-len(p["witnesses"]),p["a"]["row"],p["b"]["row"]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output",type=Path)
    parser.add_argument("--groups",type=int,default=24)
    parser.add_argument("--width",type=int,default=0,help="Pages per group, zero for all")
    parser.add_argument("--seed",type=int,default=20261120517)
    parser.add_argument("--workers",type=int,default=12)
    parser.add_argument("--broad-pairs", action="store_true", help="Also search for variable openings and endings")
    parser.add_argument("--exclude-groups", type=Path, action="append", default=[],
                        help="Directory containing prior shard-group receipts")
    args = parser.parse_args()
    args.output.mkdir(mode=0o700,parents=True,exist_ok=True)
    catalog = shards()
    if not 1 <= args.groups <= len(catalog) or args.width < 0 or args.workers < 1:
        parser.error("Invalid group, width or worker count")
    exclude = set()
    for folder in args.exclude_groups:
        exclude.update(f.name for pattern in ("*.json.gz", "candidates*/*.json.gz") for f in folder.glob(pattern))
    rng = random.Random(args.seed)
    jobs = []
    for shard in rng.sample(catalog,args.groups):
        eligible = [g for g in range(shard.groups) if f"{shard.number:03}-{g:04}.json.gz" not in exclude]
        jobs.append((shard.number,rng.choice(eligible),args.seed,args.width,args.output))
    settings = {"revision": REVISION, "seed": args.seed, "width": args.width,
                "groups": [list(job[:2]) for job in jobs], "broad_pairs": args.broad_pairs}
    _publish(args.output/"plan.json",(json.dumps(settings,indent=2)+"\n").encode())
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        list(pool.map(collect_group,jobs))
    decoded = [json.loads(gzip.decompress((args.output/f"{n:03}-{g:04}.json.gz").read_bytes())) for n,g,*_ in jobs]
    rows = [p for item in decoded for p in item["pages"]]
    summary = {"revision":REVISION,"seed":args.seed,"groups":[x[:2] for x in jobs],
               "visited":sum(x["visited"] for x in decoded),"pages_with_prose":len(rows),
               "review_lanes":Counter(p["lane"] for p in rows if p["lane"]),
               "existing_signals":Counter(p["existing"] for p in rows if p["existing"])}
    for name,value in (("pairs",source_pairs(rows,broad=args.broad_pairs)),
                       ("excerpts",[p for p in rows if p["lane"]]),("receipt",summary)):
        _publish(args.output/f"{name}.json",(json.dumps(value,ensure_ascii=False,indent=2)+"\n").encode())
    print(json.dumps(summary))


if __name__ == "__main__":
    main()
