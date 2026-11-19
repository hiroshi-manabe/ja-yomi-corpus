"""Draw and review kept and omitted original text from the current Japanese sentence filter."""

import argparse
import hashlib
import json
import os
import random
import stat
from collections import Counter, defaultdict
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlsplit

import blind_selection_review as blind
import passage_methods
import selection_manifest as manifest
import source_snapshot as source

ROOT = Path(__file__).resolve().parents[1]
DEFAULT = ROOT / "docs/representative-filter-sample-v2.json"
FORMAT = "ja-yomi-quality-only-context-sample/v2"
POLICY_SHA256 = "8b2136af9cfb2430bdb13b17ae868698a375bcefadacec8c2d546257f04de4a1"
SEED = 2026112103
GROUPS = 12
PAGES = 48
ARM_SIZES = {"retained": 20, "omitted": 12}
QUALITY_CODES = {key: value for key, value in blind.CODES.items() if key != "p"}
ITEM_FIELDS = {"example_id", "sentence_id_sha256", "decision", "quality"}


def fingerprint(obj):
    return hashlib.sha256(manifest.canonical(obj)).hexdigest()


def sample_groups():
    from sample_retained_100k import read_frame

    # Only the original source geometry of the shared 240 groups is read.
    frame = dict(read_frame())
    selected = []
    for stratum in range(GROUPS):
        rng = random.Random(f"representative-quality-v2:{SEED}:{stratum}")
        number = rng.randrange(stratum * len(frame) // GROUPS, (stratum + 1) * len(frame) // GROUPS)
        selected.append((number, rng.choice(frame[number])))
    return selected


@contextmanager
def original_rows(shard, group, cache):
    if cache is not None:
        from sample_retained_100k import read_group

        yield read_group(cache, shard.number, group)
    else:
        from projected_parquet import ProjectedShardReader

        with ProjectedShardReader(shard) as reader:
            yield reader.rows(group, columns=("text", "url"))


def read_originals(cache, groups):
    records, strata = {}, {}
    catalog = source.shards()
    for stratum, (number, group) in enumerate(groups):
        rng = random.Random(f"representative-pages-v2:{SEED}:{number}:{group}")
        indices = set(rng.sample(range(1000), PAGES))
        with original_rows(catalog[number], group, cache) as rows:
            row_ids = []
            for i, (row, record) in enumerate(rows):
                row_ids.append(row)
                if i in indices:
                    if row in records:
                        raise ValueError("Repeated source page")
                    records[row] = record
                    strata[row] = stratum
        if len(row_ids) != 1000 or row_ids[-1] - row_ids[0] != 999 or row_ids != sorted(set(row_ids)):
            raise ValueError("Expected one complete ordered 1000-page FineWeb2 group")
    if len(records) != PAGES * GROUPS:
        raise ValueError("Missing original source pages")
    return records, strata


def identity(row, fragment):
    entry = manifest.Entry(row, fragment.start, fragment.end, manifest.text_digest(fragment.text))
    return hashlib.sha256(entry.sentence_id.encode("ascii")).hexdigest()


def expand(item, record, parts, i):
    previous = parts[i - 1].text if i else ""
    following = parts[i + 1].text if i + 1 < len(parts) else ""
    try:
        host = urlsplit(record["url"]).hostname or ""
    except ValueError:
        host = ""
    return {**item, "previous": previous, "text": parts[i].text, "next": following, "source_host": host}


def choose(pools, strata):
    chosen, used = {}, set()
    for arm, n in ARM_SIZES.items():
        rng = random.Random(f"representative-draw-v2:{SEED}:{arm}")
        by_stratum = defaultdict(list)
        for row, index in sorted(pools[arm]):
            by_stratum[strata[row]].append((row, index))
        groups = sorted(by_stratum)
        rng.shuffle(groups)
        for rows in by_stratum.values():
            rng.shuffle(rows)
        panel = []
        while len(panel) < n:
            previous_count = len(panel)
            for group in groups:
                positions = by_stratum[group]
                while positions and positions[-1][0] in used:
                    positions.pop()
                if positions and len(panel) < n:
                    position = positions.pop()
                    used.add(position[0])
                    panel.append(position)
            if len(panel) == previous_count:
                break
        chosen[arm] = panel
    return chosen


def prepare(models, cache):
    import select_documents

    groups = sample_groups()
    records, strata = read_originals(cache, groups)
    batch = [
        {"id": str(row), "fineweb2_row": row, "text": data["text"], "url": data["url"]}
        for row, data in sorted(records.items())
    ]
    refs = None
    if cache is not None:
        from sample_retained_100k import campaign_sources

        refs = campaign_sources(cache)
    selected, totals = select_documents.select_documents(batch, models, campaign_references=refs)
    if totals["quality_policy_sha256"] != POLICY_SHA256:
        raise ValueError("The reviewed sample requires the registered quality-only policy")
    kept = {(int(item["id"]), item["start"], item["end"]): item["text"] for item in selected}
    if len(kept) != len(selected):
        raise ValueError("The selector repeated a span")
    contexts, pools = {}, {arm: [] for arm in ARM_SIZES}
    seen = set()
    for row, record in records.items():
        parts = list(passage_methods.source_fragments(record["text"]))
        contexts[row] = (parts, set())
        for i, part in enumerate(parts):
            key = (row, part.start, part.end)
            arm = "omitted"
            if key in kept:
                if kept[key] != part.text:
                    raise ValueError("Selected text differs from original fragment")
                seen.add(key)
                arm = "retained"
            pools[arm].append((row, i))
    if seen != kept.keys() or sum(map(len, pools.values())) != totals["fragments"]:
        raise ValueError("Source fragments and native selector totals disagree")
    chosen = choose(pools, strata)
    metadata = {
        "format": FORMAT,
        "source_revision": source.REVISION,
        "policy_sha256": totals["quality_policy_sha256"],
        "seed": SEED,
        "source_groups": [list(g) for g in groups],
        "pages_per_group": PAGES,
        "source_pages": len(records),
        "source_rows_sha256": fingerprint(sorted(records)),
        "native_stage_counts": totals,
        "population": {k: len(v) for k, v in pools.items()},
        "draw": {
            k: {
                "count": len(v),
                "represented_groups": len({strata[row] for row, _ in v}),
                "source_positions_sha256": fingerprint(v),
            }
            for k, v in chosen.items()
        },
    }
    return (metadata, chosen, contexts), records


def show(state, arm, start, stop):
    for j, (row, i) in enumerate(state[1][arm][start:stop], start + 1):
        fields = expand({}, {"url": ""}, state[2][row][0], i)
        print(
            j, json.dumps([fields[k] for k in ("previous", "text", "next")], ensure_ascii=False), flush=True
        )


def result(state, records, labels):
    meta, chosen, contexts = state
    portable, local = [], []
    for position, (arm, rank, (row, i)) in enumerate(blind.ordered_positions(chosen, SEED + 1), 1):
        quality = labels[arm][rank]
        if quality not in QUALITY_CODES.values():
            raise ValueError("Invalid linguistic quality verdict")
        parts = contexts[row][0]
        item = {
            "example_id": f"Q{position:02d}",
            "decision": arm,
            "quality": quality,
            "sentence_id_sha256": identity(row, parts[i]),
        }
        portable.append(item)
        local.append(expand(item, records[row], parts, i))
    shared = {
        **meta,
        "panels": {arm: dict(Counter(values)) for arm, values in labels.items()},
        "context_sha256": fingerprint(local),
    }
    return {**shared, "examples": portable}, {**shared, "examples": local}


def private_output(path, data):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    mode = path.parent.lstat().st_mode
    if not stat.S_ISDIR(mode) or mode & 0o077:
        raise ValueError("Use an owner-only output directory")
    if os.path.lexists(path):
        mode = path.lstat().st_mode
        if not stat.S_ISREG(mode) or stat.S_IMODE(mode) != 0o600:
            raise ValueError("Use an owner-only regular output file")
    manifest._publish(path, data)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--models", type=Path, required=True)
    cli.add_argument("--cache", type=Path, help="Optional checked original FineWeb2 group cache")
    cli.add_argument("--portable", type=Path, default=DEFAULT)
    cli.add_argument("--local", type=Path, required=True)
    cli.add_argument(
        "--verify", action="store_true", help="Replay exact policy decisions and recorded labels"
    )
    args = cli.parse_args()
    state, records = prepare(args.models, args.cache)
    if args.verify:
        public = json.loads(args.portable.read_bytes())
        verdicts = {item["sentence_id_sha256"]: item["quality"] for item in public["examples"]}
        labels = {
            arm: [verdicts[identity(r, state[2][r][0][i])] for r, i in positions]
            for arm, positions in state[1].items()
        }
        replay, local = result(state, records, labels)
        if replay != public or local != json.loads(args.local.read_bytes()):
            raise ValueError("Native filter decisions, review or original context differ")
        print("Verified the native draw, all decisions and full adjacent contexts.")
        return
    labels = blind.rate(state, show, page_size=4, seed=SEED + 1, codes=QUALITY_CODES)
    if labels is None:
        raise ValueError("Review cancelled")
    public, local = result(state, records, labels)
    private_output(args.local, manifest.canonical(local) + b"\n")
    manifest._publish(args.portable, manifest.canonical(public) + b"\n")
    print(json.dumps(public["panels"], sort_keys=True))


if __name__ == "__main__":
    main()
