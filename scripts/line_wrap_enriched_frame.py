"""Select independent production groups before reading any source or transition evidence."""
import argparse
import bisect
import hashlib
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


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("state", type=Path)
    cli.add_argument("--output", type=Path, required=True)
    args = cli.parse_args()
    args.output.write_text(json.dumps(build(args.state), indent=2, sort_keys=True) + "\n")
