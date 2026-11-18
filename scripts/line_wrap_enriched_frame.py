"""Select independent production groups before reading any source or transition evidence."""
import argparse
import bisect
import json
from functools import cache
from pathlib import Path

import audit_final_selection as audit
import line_wrap_validation_frame as first
import precision_preflight as pre
import source_snapshot as source

DOCS = Path(__file__).resolve().parents[1] / "docs"
PLAN = DOCS / "line-wrap-enriched-frame.json"
RESERVATION = DOCS / "line-wrap-enriched-reservation.json"
SEED = 20261119891
CAPS = {"rule_positive": 36, "heading_or_label": 7, "independent_turn": 6, "other_case_or_connective": 7}
RULE = "fdc6786e97a887a3a2dfc8d954bf093ef5ef6090bb54951fc1fddbc0e5d54179"
BLIND_SEEDS = (20261119892, 20261119893)
BLOCK = 64


def rank(*components):
    return pre.fingerprint([SEED, source.REVISION, *components])


def build(state):
    import benchmark_precision_nospin
    import semantic_spam_study

    old = {(shard, group.number) for shard, group in first.geometry()}
    controls = set(benchmark_precision_nospin.ROWS)
    for rows in semantic_spam_study.panels().values():
        controls.update(rows)
    for name in ("genre-supplements", "qualified-topic-supplements", "spelling-supplements"):
        controls.update(e["row"] for e in json.loads((DOCS / f"{name}.json").read_bytes())["entries"])
    ordered = sorted(controls)
    groups = []
    for shard, choices in first.eligible_groups(state):
        eligible = []
        for n, group, start, size in choices:
            i = bisect.bisect_left(ordered, start)
            if (n, group) not in old and (i == len(ordered) or ordered[i] >= start + size):
                eligible.append([n, group, start, size])
        groups.extend(sorted(eligible, key=lambda g: rank("groups", g[0], g[1]))[:20])
    groups.sort()
    if not 150 <= len(groups) <= 180:
        raise ValueError("Expected 150–180 independently eligible production groups")
    return {"revision": source.REVISION, "policy": pre.PRECISION, "rule_sha256": RULE,
            "seed": SEED, "order_seeds": list(BLIND_SEEDS), "caps": CAPS,
            "groups": groups, "groups_sha256": pre.fingerprint(groups),
            "groups_count": len(groups), "source_documents": sum(g[3] for g in groups)}


@cache
def load_plan():
    data = json.loads(PLAN.read_bytes())
    groups = data["groups"]
    if (data["revision"] != source.REVISION or data["policy"] != pre.PRECISION
            or data["rule_sha256"] != RULE or data["seed"] != SEED or data["caps"] != CAPS
            or data["order_seeds"] != list(BLIND_SEEDS) or data["groups_count"] != len(groups)
            or data["groups_sha256"] != pre.fingerprint(groups)
            or data["source_documents"] != sum(g[3] for g in groups)):
        raise ValueError("Independent validation geometry or settings changed")
    return data


def decode_reservation(data, plan):
    if (data["frame_sha256"] != plan["groups_sha256"] or data["block_size"] != BLOCK
            or pre.fingerprint(data["blocks"]) != data["blocks_sha256"]):
        raise ValueError("Boundary review reservation differs")
    geometry = {(n, g): (start, size) for n, g, start, size in plan["groups"]}
    by_shard = {}
    keys = set()
    for n, group, blocks in data["blocks"]:
        key = (n, group)
        if key not in geometry or key in keys:
            raise ValueError("Duplicate or undeclared review group")
        keys.add(key)
        start, size = geometry[key]
        rows = by_shard.setdefault(n, set())
        if blocks is None:
            rows.update(range(start, start + size))
            continue
        if not blocks or sorted(set(blocks)) != blocks or any(type(b) != int or not 0 <= b * BLOCK < size for b in blocks):
            raise ValueError("Invalid source neighborhood")
        for block in blocks:
            rows.update(range(start + block * BLOCK, start + min((block + 1) * BLOCK, size)))
    return {n: frozenset(rows) for n, rows in by_shard.items()}


@cache
def reserved_by_shard():
    data = json.loads(RESERVATION.read_bytes())
    if data["blocks_sha256"] != "b416227244e355d13b1b6039fd6a1395993c9ccb980b853ad404b588e2b36bea":
        raise ValueError("Expected the neighborhoods from the two locked reviews")
    return decode_reservation(data, load_plan())


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("state", type=Path)
    cli.add_argument("--output", type=Path, required=True)
    args = cli.parse_args()
    args.output.write_text(json.dumps(build(args.state), indent=2, sort_keys=True) + "\n")
