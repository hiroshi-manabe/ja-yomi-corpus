"""Blindly compare actual saved selections from the first six completed precision shards."""
import argparse
import hashlib
import json
import random
from collections import Counter, defaultdict
from pathlib import Path

import audit_final_selection as audit
import blind_selection_review
import collect_selection
import precision_policy
import selection_manifest as manifest
import source_snapshot as source

GROUP_SEED, ROW_SEED, DRAW_SEED, BLIND_SEED = range(20261119861, 20261119865)
PANEL_SIZES = {"retained": 36, "precision_omitted": 24}
PRECISION = "b65df807d14dd4d41db997a87cb410fc665e5edb2c5a5a7193391e0f76e654d6"
SHARDS = 6
ROWS_PER_GROUP = 64


def selected_groups(shard, settings):
    if shard.number >= SHARDS:
        return ()
    from compare_precision_coverage import group_number
    production = manifest.expected_frame(settings, shard)
    reserved = {audit.frame_group(shard, settings, **mode)[0]
                for mode in ({}, {"prospective": True}, {"final": True})}
    reserved.update(collect_selection.frame_groups(shard, collect_selection.SEED, 1000000))
    reserved.update((audit.register_group(shard)[0], group_number(shard, settings), min(production)))
    reserved.update({1: {1447}, 2: {1507}}.get(shard.number, ()))
    rng = random.Random(f"production-preflight:{GROUP_SEED}:{source.REVISION}:{shard.number}")
    return tuple(sorted(rng.sample(sorted(production - reserved), 2)))


def document_frame(shard_number, group):
    rng = random.Random(f"production-preflight:{ROW_SEED}:{source.REVISION}:{shard_number}:{group.number}")
    population = range(group.first_row, group.first_row + group.rows)
    return set(rng.sample(population, min(ROWS_PER_GROUP, len(population))))


def fingerprint(value):
    return hashlib.sha256(manifest.canonical(value)).hexdigest()


def checked_development_rows():
    from audit_literary_ratings import earlier_reviewed_rows
    from audit_source_qualification import DEVELOPMENT, INDEPENDENT
    import audit_youth_source_review as youth
    import keyword_risk_pilot as keyword
    from review_selection_sample import audit_frame
    rows = (audit.bounded_tuning_rows() | audit.register_prior_exclusions()
            | audit.reviewed_substitute_rows() | earlier_reviewed_rows())
    for seed in (2026111921, 20261119491):
        rows.update(audit_frame(seed, 12, 32))
    for seed in keyword.SEEDS:
        rows.update(keyword.frame(seed))
    for seed in (*DEVELOPMENT, *INDEPENDENT, 20261119423):
        blocks = random.Random(seed).sample(range((source.POPULATION + 31) // 32), 16)
        for block in blocks:
            rows.update(range(block * 32, min((block + 1) * 32, source.POPULATION)))
    for seed in youth.SEEDS:
        blocks = random.Random(seed).sample(range(source.POPULATION // youth.WIDTH), youth.BLOCKS)
        for block in blocks:
            rows.update(range(block * youth.WIDTH, (block + 1) * youth.WIDTH))
    return rows


def prepare(before, after):
    from projected_parquet import ProjectedShardReader
    old_settings, parent = audit.policy(before)
    new_settings, child = audit.policy(after)
    if (parent != precision_policy.PARENT or child != PRECISION or new_settings["base_policy"] != parent
            or new_settings["rules_sha256"] != precision_policy.rule_hashes()
            or new_settings["source"] != source.REVISION
            or new_settings["frame_recipe"] != old_settings["frame_recipe"]):
        raise ValueError("Unexpected production inputs or privacy implementation")
    historical = checked_development_rows()
    cleared = precision_policy.PrecisionPolicy(None)
    pools = {name: [] for name in PANEL_SIZES}
    contexts, geometry, fixed = {}, [], set()
    counts = Counter(dict.fromkeys(("source_withheld_occurrences", "source_withheld_retained",
                                    "fragment_withheld_occurrences", "fragment_withheld_retained",
                                    "public_omissions_on_fully_omitted_sources"), 0))
    for shard in source.shards()[:SHARDS]:
        with (manifest.ShardManifest(before, shard, parent, readonly=True) as old,
              manifest.ShardManifest(after, shard, child, readonly=True) as new,
              ProjectedShardReader(shard) as reader):
            for number in selected_groups(shard, new_settings):
                group, entries = audit.block(old, number)
                child_group, kept = audit.block(new, number)
                kept = set(kept)
                if group != child_group or group != reader.groups[number] or not kept.issubset(entries):
                    raise ValueError("Saved selections differ on group identity or occurrence membership")
                rows = document_frame(shard.number, group)
                if rows & (historical | fixed):
                    raise ValueError("Document frame overlaps a previous sample")
                fixed.update(rows)
                geometry.append([shard.number, number, group.first_row, group.rows])
                requested = defaultdict(list)
                for e in entries:
                    if e.row in rows:
                        requested[e.row].append(e)
                for row, record in reader.rows(number, columns=("text",)):
                    if row not in rows:
                        continue
                    counts["source_rows"] += 1
                    targets = requested.pop(row, [])
                    counts["upstream_occurrences"] += len(targets)
                    counts["downstream_occurrences"] += sum(e in kept for e in targets)
                    if not targets:
                        continue
                    if not audit.allowed_source(record["text"], old_settings) or cleared.privacy_hold(record["text"]):
                        counts["source_withheld_occurrences"] += len(targets)
                        counts["source_withheld_retained"] += sum(e in kept for e in targets)
                        continue
                    parts, hidden = audit.evidence(record)
                    page_survived = any(e in kept for e in targets)
                    positions = {(p.start, p.end): i for i, p in enumerate(parts)}
                    contexts[row] = parts, hidden
                    for e in targets:
                        e.recover(record["text"])
                        i = positions[e.start, e.end]
                        if i in hidden:
                            counts["fragment_withheld_occurrences"] += 1
                            counts["fragment_withheld_retained"] += e in kept
                            continue
                        name = "retained" if e in kept else "precision_omitted"
                        pools[name].append((row, i))
                        if not page_survived:
                            counts["public_omissions_on_fully_omitted_sources"] += 1
                if requested:
                    raise ValueError("Source did not return all requested occurrences")
    if counts["source_rows"] != len(fixed):
        raise ValueError("Source did not return the entire document frame")
    chosen = {k: audit.random_draw(sorted(v), PANEL_SIZES[k], DRAW_SEED + i)
              for i, (k, v) in enumerate(pools.items())}
    meta = {"source_revision": source.REVISION, "parent_policy": parent, "child_policy": child,
            "group_seed": GROUP_SEED, "row_seed": ROW_SEED, "draw_seed": DRAW_SEED, "blind_seed": BLIND_SEED,
            "shards": SHARDS, "groups": len(geometry), "rows_per_group": ROWS_PER_GROUP,
            "frame_sha256": fingerprint(sorted(fixed)), "geometry_sha256": fingerprint(geometry),
            "counts": dict(counts), "eligible_occurrences": {k: len(v) for k, v in pools.items()}}
    return meta, chosen, contexts


def aggregate(state, labels):
    result = audit.report(state, labels)
    for panel in result["panels"].values():
        panel.pop("receipts")
        panel.pop("aggregate_only")
    return result


def verify_aggregate(state, stored):
    meta, chosen, _ = state
    if meta != {k: v for k, v in stored.items() if k != "panels"} or set(chosen) != set(stored["panels"]):
        raise ValueError("Source frame or panel population changed")
    for key, slots in chosen.items():
        panel = stored["panels"][key]
        counts = panel["verdict_counts"]
        if (set(panel) != {"drawn", "distinct_documents", "whole_draw_sha256", "verdict_counts"}
                or panel["drawn"] != len(slots) or panel["whole_draw_sha256"] != fingerprint(slots)
                or panel["distinct_documents"] != len({row for row, _ in slots})
                or not set(counts) <= audit.RATE_LABELS or sum(counts.values()) != len(slots)
                or any(type(n) is not int or n <= 0 for n in counts.values())):
            raise ValueError("Aggregate evidence differs from the preserved draw")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("before", type=Path)
    cli.add_argument("after", type=Path)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--verify", type=Path, help="Replay the private frame and verify aggregate evidence")
    mode.add_argument("--review", type=Path, help="Read original context interactively and save aggregate verdicts")
    args = cli.parse_args()
    state = prepare(args.before, args.after)
    if args.verify:
        verify_aggregate(state, json.loads(args.verify.read_bytes()))
        print("Verified both aggregates against the saved production draws.")
    elif args.review:
        labels = blind_selection_review.rate(state, audit.show, seed=BLIND_SEED)
        if labels is not None:
            args.review.write_text(json.dumps(aggregate(state, labels), indent=2, sort_keys=True) + "\n")
    else:
        print(json.dumps(state[0], indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
