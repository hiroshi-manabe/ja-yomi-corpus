"""Collect local review candidates from bounded FineWeb2 source ranges."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import gzip
import json
from pathlib import Path
import random
import re
from urllib.parse import urlsplit

from projected_parquet import ProjectedShardReader
from selection_manifest import _publish
from source_snapshot import REVISION, shards

# A split Japanese word around a campaign keyword is a useful review lead.
INSERTION = re.compile(
    r"[ぁ-ゖ](?:[A-Z]{2,}[A-Z0-9-]{3,}|[0-9][A-Za-z][A-Za-z0-9-]{4,})"
    r"(?:試験|資格|攻略|復習|問題|トレーニング)[一-龯ぁ-ゖ]{0,12}[ぁ-ゖ]"
)
EXAM_CODE = re.compile(r"(?=[A-Za-z0-9._-]*[0-9])(?=[A-Za-z0-9._-]*[A-Za-z])[A-Za-z0-9][A-Za-z0-9._-]{4,}")
INLINE_LINK = re.compile(
    r"(?<=[ぁ-ゖァ-ヶ一-龯])https?://[A-Za-z0-9./_%+~?=\-]+\.html?(?=[ぁ-ゖァ-ヶ一-龯])",
    re.IGNORECASE,
)
AD_TERMS = re.compile(r"試験|資格|資料|問題集|弊社|合格|認定|トレーニング")
STORY_TERMS = re.compile(r"だった|ていた|といった|てきた|ぼく|僕|彼女|彼は|わたし|してしま|というのだ|と言った")
SPIN = re.compile(
    r"(?:した(?:のの|ことこと)|(?:にはを|のでを|ではを|のをを)(?=[ぁ-ゖ])|"
    r"しますします|(?:行って|行き|話し|食べ)まし[一-龯ァ-ヶ]{2,10}た)"
)
WINDOW = re.compile(r"[^。！？\r\n]{15,240}[。！？]")
END = re.compile(r"[ぁ-ゖ]{4,}")


def windows(text):
    return [m for m in WINDOW.finditer(text) if END.search(m[0]) or len(m[0]) >= 35]


def inspect(text, host, anchors, seed_hosts):
    matches = [(text.find(q), q) for q in anchors if q in text]
    if matches:
        start, quote = max(matches, key=lambda item: len(item[1]))
        return 1000 + len(matches), start, quote, "verified_phrase"
    inline = INLINE_LINK.search(text)
    if inline:
        return 380, inline.start(), inline[0], "inline_link"
    suspects = list(INSERTION.finditer(text))
    if suspects:
        for match in suspects:
            before = text[max(0, match.start()-115):match.start()]
            after = text[match.end():match.end()+115]
            if EXAM_CODE.search(match[0]) and STORY_TERMS.search(before + after) and len(AD_TERMS.findall(before + after)) <= 2:
                return 300+len(suspects), match.start(), match[0], "exam_in_prose"
        match = suspects[0]
        return 100+len(suspects), match.start(), match[0], "insertion_pattern"
    if len(AD_TERMS.findall(text[:2500])) >= 6 and EXAM_CODE.search(text[:3000]):
        for match in windows(text):
            if STORY_TERMS.search(match[0]) and not AD_TERMS.search(match[0]):
                context = text[max(0,match.start()-170):match.end()+170]
                if EXAM_CODE.search(context) and AD_TERMS.search(context):
                    return 240, match.start(), match[0], "exam_context_switch"
    if host in seed_hosts:
        return 70, 0, "", "same_host"
    defects = list(SPIN.finditer(text))
    if defects:
        match = defects[0]
        return 25+min(15,len(defects)), match.start(), match[0], "broken_join"
    return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pages", type=Path, help="Local page inventory with shard and group")
    parser.add_argument("seeds", type=Path, help="Visually checked seed quotes and hostnames")
    parser.add_argument("output", type=Path)
    parser.add_argument("--workers", type=int, default=10)
    parser.add_argument("--random-shards", type=int, default=32)
    parser.add_argument("--groups-per-shard", type=int, default=1)
    parser.add_argument("--seed", type=int, default=20261120)
    args = parser.parse_args()
    catalog = shards()
    if not 0 <= args.random_shards <= len(catalog):
        parser.error("--random-shards must be between zero and the source shard count")
    if args.workers < 1 or args.groups_per_shard < 1:
        parser.error("--workers and --groups-per-shard must be positive")
    sources = json.loads(args.pages.read_bytes())
    known = json.loads(args.seeds.read_bytes())
    anchors = tuple({r["quote"] for r in known if len(r.get("quote","")) >= 16})
    hosts = {r["host"] for r in known if r.get("host")}
    known_rows = {r["row"] for r in known}
    by_shard = {}
    for row in sources:
        by_shard.setdefault(row["shard"], set()).add(row["group"])
    for shard in random.Random(args.seed).sample(catalog,args.random_shards):
        chooser = random.Random(f"{args.seed}:{shard.number}")
        by_shard.setdefault(shard.number,set()).update(
            chooser.sample(range(shard.groups), min(shard.groups, args.groups_per_shard))
        )
    args.output.mkdir(parents=True, exist_ok=True)

    def scan(job):
        number, groups = job
        with ProjectedShardReader(catalog[number]) as reader:
            for group in sorted(groups):
                dest = args.output / f"{number:03}-{group:04}.json.gz"
                if dest.exists():
                    continue
                rows = []
                for row, record in reader.rows(group,columns=("text","url")):
                    if row in known_rows:
                        continue
                    text = record["text"]
                    try:
                        host = urlsplit(record["url"]).hostname
                    except ValueError:
                        continue
                    hit = inspect(text,host,anchors,hosts)
                    if hit:
                        score, start, quote, reason = hit
                        if reason == "same_host":
                            # Show a cross-page lead near the middle of the original prose.
                            prose = windows(text)
                            if prose:
                                start = prose[len(prose)//2].start()
                        rows.append(dict(row=row,host=host,shard=number,group=group,
                                         revision=REVISION,reason=reason,score=score,quote=quote,
                                         excerpt=text[max(0,start-125):start+len(quote)+260]))
                payload = json.dumps(rows,ensure_ascii=False).encode()
                _publish(dest,gzip.compress(payload,mtime=0))
        return len(groups)

    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        for i, _ in enumerate(pool.map(scan,sorted(by_shard.items())),1):
            if i%8==0:
                print(f"{i}/{len(by_shard)} shards",flush=True)


if __name__ == "__main__":
    main()
