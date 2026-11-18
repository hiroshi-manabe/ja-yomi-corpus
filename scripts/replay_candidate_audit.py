"""Verify a published candidate audit against immutable assessed groups and pinned source text."""

import argparse
import hashlib
import inspect
import json
import random
import sys
import zlib
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path


def verify(audit, directory, rules):
    # Read the exact selection implementation named by the audit, even after
    # the main repository's selection methods change.
    sys.path.insert(0, str(rules.resolve()))
    import collect_selection
    import compare_selection
    import selection_manifest as manifest
    import source_snapshot as source
    from privacy_screen import private_spans, public_fragment_mask

    recipe = json.loads((directory / "policy.json").read_text(encoding="utf8"))
    digest = hashlib.sha256(manifest.canonical(recipe)).hexdigest()
    if digest != audit["policy_sha256"] or source.REVISION != audit["source_revision"]:
        raise ValueError("Selection policy or source revision differs")
    for file, expected in recipe["rule_files_sha256"].items():
        if hashlib.sha256((rules / file).read_bytes()).hexdigest() != expected:
            raise ValueError(f"Archived selection rule differs: {file}")
    cap = recipe["document_cap"]
    functions = ((collect_selection._cap_spans, cap["implementation_sha256"]),
                 (compare_selection.evaluate_row, recipe["evaluate_row_sha256"]))
    for fn, expected in functions:
        if hashlib.sha256(inspect.getsource(fn).encode()).hexdigest() != expected:
            raise ValueError("Selection function differs")
    if recipe["templates"] != "none":
        raise ValueError("This audited candidate uses no geographic index")

    sample = audit["sampling"]
    rng = random.Random(sample["frame_seed"])
    group_table = {(g["shard"], g["group"]): g for g in audit["groups"]}
    groups_read = set()
    by_shard = []
    expected_spans = {}
    for number in sample["shards"]:
        shard = source.shards()[number]
        row_ids = []
        with manifest.ShardManifest(directory, shard, digest, readonly=True) as checkpoints:
            first_groups = checkpoints.db.execute(
                """SELECT group_id, first_row, rows, selections FROM groups
                WHERE disposition='assessed' ORDER BY group_id LIMIT ?""",
                (sample["eligible_groups_per_shard"],)).fetchall()
            groups = sorted(rng.sample(first_groups, sample["groups_drawn_per_shard"]))
            for group_id, first, length, count in groups:
                key = (number, group_id)
                groups_read.add(key)
                record = group_table[key]
                group = source.Group(group_id, first, length)
                blob, stored = checkpoints.db.execute(
                    "SELECT spans, digest FROM groups WHERE group_id=?", (group_id,)).fetchone()
                payload = zlib.decompress(blob)
                if (hashlib.sha256(payload).digest() != stored or stored.hex() != record["group_sha256"]
                        or (first, length, count) != (record["first_row"], record["rows"], record["selected_in_manifest"])):
                    raise ValueError("Checkpoint block differs from audit snapshot")
                entries = list(manifest._ordered(group, manifest._decode(group, payload)))
                if len(entries) != count:
                    raise ValueError("Checkpoint count differs")
                sampled = rng.sample(range(first, first + length), sample["rows_per_group"])
                row_ids.extend(sampled)
                expected_spans.update((d, set()) for d in sampled)
                for entry in entries:
                    if entry.row in expected_spans:
                        expected_spans[entry.row].add(entry)
        by_shard.append(row_ids)
    if groups_read != set(group_table):
        raise ValueError("Selected source groups differ")

    def fetch(ids):
        return dict(source.selected_rows(ids, columns=("text",)))

    with ThreadPoolExecutor(max_workers=len(by_shard)) as workers:
        documents = {d: record for found in workers.map(fetch, by_shard) for d, record in found.items()}
    if set(documents) != set(expected_spans):
        raise ValueError("Pinned source omitted a sampled document")
    pools = defaultdict(list)
    for d, record in sorted(documents.items()):
        text = record["text"]
        parts, masks = compare_selection.evaluate_row(record)
        allowed = public_fragment_mask(parts, private_spans(text))
        eligible = masks[recipe["method"]]
        spans = [(parts[i].start, parts[i].end) for i in sorted(eligible)]
        capped = set(collect_selection._cap_spans(d, spans, cap["limit"], cap["seed"]))
        replay = {manifest.Entry.from_text(d, a, b, text) for a, b in capped}
        if replay != expected_spans[d]:
            raise ValueError("Source spans and saved candidate entries differ")
        near = (masks["strict"] | masks["hybrid"]) - eligible
        by_keywords = masks["bounded"] - eligible
        for i in sorted(allowed):
            a, b = parts[i].start, parts[i].end
            coordinate = (d, a, b)
            if (a, b) in capped:
                pools["retained"].append(coordinate)
            else:
                pools["rejected"].append(coordinate)
                if i in eligible:
                    pools["cap_only"].append(coordinate)
                if i in near:
                    pools["near_quality"].append(coordinate)
                if i in by_keywords:
                    pools["keyword_only"].append(coordinate)
    for pool, panel in audit["panels"].items():
        if len(pools[pool]) != audit["scope"]["pool_sizes"][pool]:
            raise ValueError(f"Pool size differs: {pool}")
        sample_rng = random.Random(sample["pool_seeds"][pool])
        drawn = sample_rng.sample(pools[pool], panel["drawn"])
        hashes = set()
        for d, a, b in drawn:
            entry = manifest.Entry.from_text(d, a, b, documents[d]["text"])
            hashes.add(hashlib.sha256(entry.sentence_id.encode("ascii")).hexdigest())
        published = set(panel["receipts"])
        if not published <= hashes or len(hashes) - len(published) != panel["suppressed_receipts"]:
            raise ValueError(f"Published receipts differ: {pool}")
    result = {"verified_groups": len(group_table), "verified_rows": len(documents),
              "verified_selections": sum(len(s) for s in expected_spans.values()),
              "published_receipts_checked": sum(len(p["receipts"]) for p in audit["panels"].values())}
    if result["verified_selections"] != audit["scope"]["saved_selections_replayed"]:
        raise ValueError("Replay selection count differs")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("audit", type=Path)
    parser.add_argument("candidate_directory", type=Path)
    parser.add_argument("--policy-scripts", type=Path, default=Path(__file__).resolve().parent,
                        help="Scripts directory of the exact Git revision used by the selection")
    args = parser.parse_args()
    print(json.dumps(verify(json.loads(args.audit.read_text()), args.candidate_directory, args.policy_scripts)))
