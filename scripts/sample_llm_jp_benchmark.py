"""Sample Japanese LLM-jp level2 pages with bounded Parquet reads."""

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import random
import re
from types import SimpleNamespace
from urllib.parse import urlsplit

import pyarrow.parquet as pq
import requests

from quality_passages import Document
from sample_fineweb2_benchmark import genre_hint
from selection_manifest import _publish
from source_snapshot import VirtualParquet

HUB = "https://huggingface.co"
REPOSITORY = "chatblanc-ciel/llm-jp-corpus-v3"
REVISION = "cf9633dfd6d8090f1431687de68d41d4216cc565"
CRAWLS = ("2020-40", "2021-31", "2022-33", "2023-40")
STOP = re.compile(r"[。！？!?][」』）】”]*$")
HIRAGANA = re.compile("[ぁ-ゖ]")


def groups(crawl, seed):
    prefix = f"ja/ja_cc/level2/CC-MAIN-{crawl}"
    response = requests.get(f"{HUB}/api/datasets/{REPOSITORY}/tree/{REVISION}/{prefix}", timeout=20)
    response.raise_for_status()
    files = sorted((r["path"], r["size"]) for r in response.json() if r["path"].endswith(".parquet"))
    return random.Random(f"{seed}:{crawl}").sample(files, 4)


def read_group(spec, seed, limit):
    path, size = spec
    rng = random.Random(f"{seed}:{path}")
    with VirtualParquet(SimpleNamespace(path=path, size=size), 0) as stream:
        stream.url = f"{HUB}/datasets/{REPOSITORY}/resolve/{REVISION}/{path}"
        parquet = pq.ParquetFile(stream)
        group = rng.randrange(parquet.num_row_groups)
        records = parquet.read_row_group(group, columns=["text", "meta"]).to_pylist()
        transferred = stream.bytes_received
    positions = list(range(len(records)))
    rng.shuffle(positions)
    rows = []
    used_sites = set()
    for position in positions:
        record = records[position]
        meta = json.loads(record["meta"]) if isinstance(record["meta"], str) else record["meta"]
        url = (meta or {}).get("url") or ""
        try:
            host = urlsplit(url).hostname
        except ValueError:
            continue
        if not host or host.removeprefix("www.") in used_sites:
            continue
        text = record["text"]
        page = Document(text)
        eligible = [
            i for i in sorted(page.candidates())
            if 0 < i < len(page.parts) - 1
            and 25 <= len(page.surfaces[i]) <= 160
            and STOP.search(page.surfaces[i])
            and len(HIRAGANA.findall(page.surfaces[i])) >= 5
        ]
        if not eligible:
            continue
        index = rng.choice(eligible)
        part = page.parts[index]
        previous, center, following = page.surfaces[index-1:index+2]
        if text[part.start:part.end] != center:
            raise ValueError("Source offset does not reproduce the selected sentence")
        rows.append(dict(
            source="LLM-jp", source_revision=REVISION, url=url, host=host, path=path,
            crawl=path.split("/")[-2], group=group, record_in_group=position,
            start=part.start, end=part.end, previous=previous, text=center, next=following,
            genre_hint=genre_hint(host, " ".join((previous, center, following)), text),
        ))
        used_sites.add(host.removeprefix("www."))
        if len(rows) == limit * 2:
            break
    return rows, transferred


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--seed", type=int, default=20261123)
    parser.add_argument("--per-group", type=int, default=60)
    args = parser.parse_args()
    if args.per_group < 1:
        parser.error("--per-group must be positive")
    with ThreadPoolExecutor(max_workers=6) as pool:
        specs = [spec for group in pool.map(lambda c: groups(c, args.seed), CRAWLS) for spec in group]
        batches = pool.map(lambda spec: read_group(spec, args.seed, args.per_group), specs)
        rows = []
        hosts = set()
        surfaces = set()
        bytes_read = 0
        for candidates, transferred in batches:
            bytes_read += transferred
            retained = 0
            for row in candidates:
                site = row["host"].removeprefix("www.")
                if site in hosts or row["text"] in surfaces:
                    continue
                hosts.add(site)
                surfaces.add(row["text"])
                rows.append(row)
                retained += 1
                if retained == args.per_group:
                    break
            if retained != args.per_group:
                raise ValueError(f"Could not fill row-group quota: {retained}/{args.per_group}")
    random.Random(args.seed).shuffle(rows)
    args.output.mkdir(parents=True, exist_ok=True)
    _publish(args.output / "draw.json", json.dumps(rows, ensure_ascii=False, indent=2).encode())
    summary = dict(
        sentences=len(rows), source_revision=REVISION, seed=args.seed, bytes_read=bytes_read,
        shards=len(specs), crawls=Counter(r["crawl"] for r in rows),
        genres=Counter(r["genre_hint"] for r in rows),
    )
    _publish(args.output / "summary.json", (json.dumps(summary, indent=2) + "\n").encode())
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
