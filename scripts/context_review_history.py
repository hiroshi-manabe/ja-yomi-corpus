"""Reconstruct prior contextual-review reservations without fetching source text."""

import hashlib
import json
import random
from functools import cache
from pathlib import Path

import collect_selection
import precision_preflight
import selection_manifest as manifest
import source_snapshot as source


DOCS = Path(__file__).resolve().parents[1] / "docs"
PRODUCTION_SEED = 2026111917
PRODUCTION_STRIDE = 64

# The 12 groups used by commercial_context_audit.draw, both groups per shard.
# The following groups are the production intersections of the original
# 350-group chapter survey and the separate 175-group directory study.
# One more full group covers the later manual reading of an entire story.
COMMERCIAL_GROUPS = ((0, 277), (0, 1290), (1, 1173), (1, 2479), (2, 1169), (2, 2444),
                     (3, 597), (3, 2640), (4, 1364), (4, 2245), (5, 74), (5, 1799))
CHAPTER_GROUPS = ((23, 766), (80, 2373), (102, 2283), (122, 1647), (145, 475))
DIRECTORY_GROUPS = ((76, 1524),)
STORY_GROUP = (133, 1325)
ROWS_SHA256 = "44e2c8100dfc95e6743d4f389079b29af42437a92038fbf541c233194a968e4a"


def _report(name):
    return json.loads((DOCS / name).read_bytes())


def early_candidate_rows():
    report = _report("actual-candidate-audit.json")
    sampling = report["sampling"]
    rng = random.Random(sampling["frame_seed"])
    saved = {(g["shard"], g["group"]): g for g in report["groups"]}
    visited = set()
    rows = set()
    catalog = source.shards()
    for number in sampling["shards"]:
        frame = collect_selection.frame_groups(catalog[number], PRODUCTION_SEED, PRODUCTION_STRIDE)
        options = frame[:sampling["eligible_groups_per_shard"]]
        for group in sorted(rng.sample(options, sampling["groups_drawn_per_shard"])):
            record = saved[number, group]
            visited.add((number, group))
            first = record["first_row"]
            rows.update(rng.sample(range(first, first + record["rows"]), sampling["rows_per_group"]))
    if visited != set(saved) or len(rows) != report["scope"]["rows_replayed"]:
        raise ValueError("Early contextual review geometry changed")
    return rows


def _privacy_adjudication_rows():
    frame = _report("privacy-adjudication.json")["frame"]
    width = frame["block_documents"]
    population = frame["source_rows"]
    seeds = (*frame["development_reflag_seeds"], frame["development_fresh_seed"],
             frame["validation_seed"], *frame["document_stress_seeds"], *frame["final_source_stress_seeds"])
    rows = set()
    for seed in seeds:
        rng = random.Random(seed)
        blocks = rng.sample(range((population + width - 1) // width), frame["blocks_per_seed"])
        for block in blocks:
            rows.update(range(block * width, min((block + 1) * width, population)))
    return rows


def _group_rows():
    # Each listed group was verified against its actual archived Parquet geometry.
    catalog = source.shards()
    rows = set()
    for number, group in (*COMMERCIAL_GROUPS, *CHAPTER_GROUPS, *DIRECTORY_GROUPS, STORY_GROUP):
        shard = catalog[number]
        if group not in collect_selection.frame_groups(shard, PRODUCTION_SEED, PRODUCTION_STRIDE):
            raise ValueError("Expected a production group with reviewed source contexts")
        first = shard.first_row + group * 1000
        rows.update(range(first, first + 1000))
    return rows


@cache
def reserved_rows():
    """Return document IDs exposed or potentially exposed in these historical frames."""
    from semantic_spam_study import panels

    rows = precision_preflight.checked_development_rows()
    rows.update(early_candidate_rows())
    rows.update(_privacy_adjudication_rows())
    rows.update(_group_rows())
    rows.update(int(row) for row in _report("document-cap-review.json"))
    for part in panels().values():
        rows.update(part)
    if hashlib.sha256(manifest.canonical(sorted(rows))).hexdigest() != ROWS_SHA256:
        raise ValueError("Historical contextual-review reservations changed")
    return frozenset(rows)
