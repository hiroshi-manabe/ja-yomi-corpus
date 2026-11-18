"""Count polished literary URL hits and verify a bounded group of publisher body matches."""

import argparse
import hashlib
import json
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from itertools import groupby
from pathlib import Path

import audit_final_selection as audit
import audit_literary_ratings as ratings
import chapter_frame as chapter
import selection_manifest as manifest
import source_snapshot as source


POLISHED = "0d611c12eb4a380c646fee01ee07a08bcd7b572a8ebda8324e206e27d518195d"
INVENTORY = "5a5f01e9f449232276c1ef7ec31056fc9b6280714f6b5ff59d2a18409b14efbe"
BASELINE = "48caf0b18ce12360d96f8f446fe5a7275a5abd94ff737c131db1e52fe4384cdd"
KINDS = ("kakuyomu-episode", "hameln", "estar", "alphapolis")
SAMPLE_SEED = 20261119967
PER_KIND = 12


def previous_narration(state):
    published = chapter.load_json(Path(__file__).resolve().parents[1] / "docs/genre-supplements.json")
    item, = (v for v in published["entries"] if v["digest"] == "12d5f211ee2aad56e3e5d428325255ee")
    target = manifest.Entry(item["row"], item["start"], item["end"], bytes.fromhex(item["digest"]))
    shard = next(sh for sh in source.shards() if sh.first_row <= target.row < sh.first_row + sh.rows)
    directory = state / "candidate-04-polished/candidates"
    settings, policy = audit.policy(directory)
    if policy != POLISHED or published["revision"] != source.REVISION:
        raise ValueError("Previously reviewed narration has different source provenance")
    sealed, _ = audit.frame_group(shard, settings, final=True)
    with manifest.ShardManifest(directory, shard, policy, readonly=True) as db:
        group, = db.db.execute("SELECT group_id FROM groups WHERE first_row<=? AND first_row+rows>?",
                               (target.row, target.row)).fetchone()
        if group == sealed:
            raise ValueError("Earlier reviewed work would open a reserved group")
        entries = audit.block(db, group)[1]
    if target not in entries:
        raise ValueError("Expected reviewed occurrence is absent")
    return {"publisher": "kakuyomu-episode", "confirmed_occurrences": 1,
            "other_polished_occurrences_on_source": sum(e.row == target.row for e in entries) - 1,
            "positive_sentence_id_sha256": [hashlib.sha256(target.sentence_id.encode("ascii")).hexdigest()]}


def unsealed_polished_occurrences(state):
    directory = state / "candidate-04-polished/candidates"
    settings, policy = audit.policy(directory)
    inventory = chapter.load_json(state / "release-candidate-02/polished-inventory.json")
    if policy != POLISHED or chapter.digest(inventory) != INVENTORY:
        raise ValueError("Expected the completed polished selection")
    total = 0
    for shard in source.shards():
        sealed, _ = audit.frame_group(shard, settings, final=True)
        with manifest.ShardManifest(directory, shard, policy, readonly=True) as db:
            logical = hashlib.sha256(db.header)
            geometry = db.db.execute(
                "SELECT group_id,first_row,rows,disposition,selections,digest FROM groups ORDER BY group_id")
            # Bind all group fingerprints without opening any extra occurrence blocks.
            for number, first, rows, stage, count, digest in geometry:
                logical.update(manifest.canonical([number, first, rows, stage, count, digest.hex()]) + b"\n")
                if stage == "assessed" and number != sealed:
                    total += count
            if logical.hexdigest() != inventory["shards"][shard.number]["logical_sha256"]:
                raise ValueError("Polished group commitments disagree with complete inventory")
    return total


def scan(state, workers=2, *, kinds=KINDS):
    polished = state / "candidate-04-polished/candidates"
    settings, policy = audit.policy(polished)
    inventory = chapter.load_json(state / "release-candidate-02/polished-inventory.json")
    baseline = state / "literary-frame/expanded-v2/cache" / ratings.PLAN
    if (policy != POLISHED or chapter.digest(inventory) != INVENTORY
            or chapter.digest(chapter.load_json(baseline / "plan.json")) != ratings.PLAN):
        raise ValueError("Unexpected production policy, inventory or literary frame")

    def one(shard):
        frame = manifest.expected_frame(settings, shard)
        sealed, _ = audit.frame_group(shard, settings, final=True)
        saved = chapter.load_json(baseline / "baseline" / f"{shard.number:03d}.json")
        expected = {"plan": ratings.PLAN, "shard": shard.number, "groups_sha256": chapter.digest(sorted(frame))}
        data = saved["data"]
        if (saved["identity"] != expected or chapter.digest([expected, data]) != saved["sha256"]
                or data["hit_groups"] != sorted(set(data["hit_groups"]) & frame)):
            raise ValueError("URL checkpoint or production geometry changed")
        receipt = chapter.load_json(polished / "provenance" / f"{shard.number:03d}.json")
        if receipt["refined"] != inventory["shards"][shard.number]:
            raise ValueError("Polished shard differs from bound complete inventory")
        groups = Counter(scanned=data["groups_scanned"], source_documents=data["documents"],
                         recognized=len(data["hit_groups"]), sealed_hit=int(sealed in data["hit_groups"]))
        seen = Counter()
        counts = defaultdict(Counter)
        candidates = []
        for kind in kinds:
            counts[kind]["full_frame_documents"] = data["raw_documents"].get(kind, 0)
        if kinds != KINDS and not any(data["raw_documents"].get(k) for k in kinds):
            return groups, counts, candidates, chapter.digest(data)
        with source.open_shard(shard, read_ahead=0) as reader, manifest.ShardManifest(
                polished, shard, policy, readonly=True) as db:
            groups["sealed_source_documents"] = reader.groups[sealed].rows
            for number in data["hit_groups"]:
                if number == sealed:
                    continue
                geo, entries = audit.block(db, number)
                if geo != reader.groups[number]:
                    raise ValueError("Shards disagree on original row-group geometry")
                byrow = {row: list(v) for row, v in groupby(entries, key=lambda e: e.row)}
                matches = 0
                for row, kind in chapter.url_kinds(reader, geo):
                    seen[kind] += 1
                    matches += 1
                    if kind not in kinds:
                        continue
                    counts[kind]["unsealed_documents"] += 1
                    if row in byrow:
                        counts[kind]["polished_documents"] += 1
                        counts[kind]["polished_occurrences"] += len(byrow[row])
                        rank = chapter.digest([SAMPLE_SEED, source.REVISION, kind, row])
                        candidates.append((rank, kind, row, byrow[row]))
                if not matches:
                    raise ValueError("A saved hit group no longer contains any recognized URL")
                if kinds != KINDS and all(seen[k] == data["raw_documents"].get(k, 0) for k in kinds):
                    break
            groups["url_and_metadata_bytes"] = reader.source.bytes_received
        if any(count > data["raw_documents"].get(kind, 0) for kind, count in seen.items()) or (
                sealed not in data["hit_groups"] and any(seen[k] != data["raw_documents"].get(k, 0) for k in kinds)):
            raise ValueError("URL counts disagree with the complete baseline")
        return groups, counts, candidates, chapter.digest(data)

    groups = Counter()
    counts = defaultdict(Counter)
    candidates = defaultdict(list)
    digests = []
    with ThreadPoolExecutor(workers) as pool:
        for n, (group_counts, per_kind, rows, receipt) in enumerate(pool.map(one, source.shards()), 1):
            groups.update(group_counts)
            for kind in kinds:
                counts[kind].update(per_kind[kind])
            for rank, kind, row, entries in rows:
                candidates[kind].append((rank, row, entries))
            digests.append(receipt)
            if n % 25 == 0:
                import sys
                print(f"{n}/175 shards", file=sys.stderr, flush=True)
    if chapter.digest(digests) != BASELINE:
        raise ValueError("Complete literary baseline differs")
    panel = {kind: sorted(items)[:PER_KIND] for kind, items in candidates.items()}
    return {"source_revision": source.REVISION, "polished_policy": POLISHED, "inventory_sha256": INVENTORY,
            "baseline_sha256": BASELINE, "groups": dict(groups), "url_counts": counts,
            "sample_seed": SAMPLE_SEED, "sample_limit_per_publisher": PER_KIND}, panel


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("state", type=Path)
    cli.add_argument("--output", type=Path, required=True)
    cli.add_argument("--workers", type=int, choices=(1, 2), default=2)
    args = cli.parse_args()
    result, panel = scan(args.state, args.workers)
    result["unsealed_polished_occurrences"] = unsealed_polished_occurrences(args.state)
    result["separate_previously_reviewed_narration"] = previous_narration(args.state)
    from publisher_body_match import check_panel
    result["body_panel"] = check_panel(panel)
    args.output.write_text(json.dumps(result, ensure_ascii=False, sort_keys=True, indent=2) + "\n")
