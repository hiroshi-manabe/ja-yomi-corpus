"""Create or verify private direct-boundary masks bound to the actual precision inventory."""
import argparse
import hashlib
import json
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path

import line_wrap_mask_storage as storage
from line_wrap_profile import excluded_ordinals, flags, profile
import precision_policy
import selection_manifest as manifest
import source_snapshot as source
from projected_parquet import MAX_WINDOW, ProjectedShardReader

Q5 = "b65df807d14dd4d41db997a87cb410fc665e5edb2c5a5a7193391e0f76e654d6"
FORMAT = "ja-yomi-line-wrap-mask/v1"


def fingerprint(value):
    return hashlib.sha256(manifest.canonical(value)).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def publish(path, value):
    manifest._publish(path, manifest.canonical(value) + b"\n")


def configuration(q5_root, policy):
    settings = read(Path(q5_root) / "policy.json")
    if (policy != Q5 or fingerprint(settings) != policy or settings.get("method") != "precision_refinement"
            or settings.get("source") != source.REVISION or settings.get("rules_sha256") != precision_policy.rule_hashes()):
        raise ValueError("Mask requires the declared precision recipe and pinned source semantics")
    return settings


def verified_parent(q5_root, shard, saved, settings):
    info = saved.summary(frame=manifest.expected_frame(settings, shard))
    evidence = read(Path(q5_root) / "provenance" / f"{shard.number:03d}.json")
    if (set(evidence) != {"base", "refined"} or evidence["refined"] != info
            or evidence["base"].get("number") != shard.number):
        raise ValueError("Mask upstream shard differs from its completion receipt")
    return info


def binding(policy, summary):
    decision = profile()
    return {"policy_sha256": policy, "shard_sha256": summary["logical_sha256"],
            "rule_sha256": decision["rule_sha256"], "profile_sha256": fingerprint(decision)}


class BoundMask:
    def __init__(self, mask, saved, summary):
        self._mask = mask
        self._blocks = tuple(saved.db.execute(
            "SELECT first_row,rows,selections,digest FROM groups ORDER BY group_id"))
        data = mask.summary
        if (data["groups"] != len(self._blocks) or data["upstream"] != summary["sentences"]
                or data["binding"]["shard_sha256"] != summary["logical_sha256"]):
            raise ValueError("Mask geometry or upstream inventory differs from its provenance")
        for number, (_, _, count, digest) in enumerate(self._blocks):
            mask.for_group(number, digest.hex(), count)
        self.receipt = {"shard": data["shard"], "groups": data["groups"], "upstream": data["upstream"],
                        "excluded": data["excluded"], "remaining": data["upstream"] - data["excluded"],
                        "shard_sha256": summary["logical_sha256"], "root_sha256": data["root_sha256"]}

    def nonempty_groups(self):
        return self._mask.nonempty_groups()

    def for_group(self, group, original_q5_entries):
        if not 0 <= group.number < len(self._blocks):
            raise ValueError("Unknown source group")
        first, size, count, digest = self._blocks[group.number]
        if (group.first_row, group.rows) != (first, size):
            raise ValueError("Mask source group bounds differ")
        entries = list(original_q5_entries)
        raw, actual_count = manifest._encode(group, entries)
        if actual_count != count or hashlib.sha256(raw).digest() != digest:
            raise ValueError("Candidate occurrence sequence differs from the original precision block")
        veto = self._mask.for_group(group.number, digest.hex(), count)
        return [entry for ordinal, entry in enumerate(entries) if ordinal not in veto]


@contextmanager
def open_shard(mask_dir, q5_root, shard, q5_policy_sha):
    settings = configuration(q5_root, q5_policy_sha)
    with manifest.ShardManifest(q5_root, shard, q5_policy_sha, readonly=True) as saved:
        summary = verified_parent(q5_root, shard, saved, settings)
        mask = storage.load_shard(mask_dir, shard.number, binding(q5_policy_sha, summary))
        yield BoundMask(mask, saved, summary)


class TextShardReader(ProjectedShardReader):
    """Keep a single bounded, exact compressed text chunk for the lifetime of its group read."""

    def rows(self, group_number, columns=("text",)):
        if tuple(columns) != ("text",):
            raise ValueError("Boundary replay reads only the source text column")
        meta = self.parquet.metadata.row_group(group_number)
        chunks = [meta.column(i) for i in range(meta.num_columns) if meta.column(i).path_in_schema == "text"]
        if len(chunks) != 1:
            raise ValueError("Pinned source lacks its expected text column")
        chunk = chunks[0]
        start = chunk.dictionary_page_offset if chunk.dictionary_page_offset is not None else chunk.data_page_offset
        size = chunk.total_compressed_size
        if (not chunk.file_path and start is not None and 4 <= start and 0 < size <= MAX_WINDOW
                and start + size <= self.shard.size - self.shard.footer_length - 8):
            self.source.window = (start, self.source.fetch(start, start + size))
        try:
            yield from source.ShardReader.rows(self, group_number, columns)
        finally:
            self.source.window = None


def check_group(reader, group, entries):
    by_row = defaultdict(list)
    for ordinal, entry in enumerate(entries):
        by_row[entry.row].append((ordinal, entry))
    dropped = []
    visited = 0
    for row, record in reader.rows(group.number, columns=("text",)):
        if row != group.first_row + visited:
            raise ValueError("Incomplete source group during boundary replay")
        visited += 1
        items = by_row.pop(row, ())
        if items:
            dropped.extend(excluded_ordinals(record["text"], items))
    if by_row or visited != group.rows:
        raise ValueError("Source omitted precision occurrences")
    return dropped


def build_shard(mask_dir, q5_root, shard, policy, *, replay=False):
    settings = configuration(q5_root, policy)
    with manifest.ShardManifest(q5_root, shard, policy, readonly=True) as saved:
        summary = verified_parent(q5_root, shard, saved, settings)
        expected = binding(policy, summary)
        exists = (Path(mask_dir) / f"shard-{shard.number:03d}.json").is_file()
        if exists and not replay:
            mask = storage.load_shard(mask_dir, shard.number, expected)
        else:
            groups = []
            with TextShardReader(shard) as reader:
                for group, entries, digest in saved.blocks():
                    if group != reader.groups[group.number]:
                        raise ValueError("Original source disagrees with precision group geometry")
                    dropped = check_group(reader, group, entries) if entries else []
                    groups.append((group.number, digest.hex(), len(entries), dropped))
            mask = storage.write_shard(mask_dir, shard.number, expected, groups)
        return BoundMask(mask, saved, summary).receipt


def verify(mask_dir, q5_root, q5_policy_sha, inventory):
    config = configuration(q5_root, q5_policy_sha)
    expected = read(Path(q5_root) / "refinement.json")
    digest = fingerprint(inventory)
    if (inventory.get("revision") != source.REVISION or inventory.get("policy_sha256") != q5_policy_sha
            or expected.get("policy_sha256") != q5_policy_sha or expected.get("inventory_sha256") != digest
            or expected.get("sentences") != inventory["sentences"] or expected.get("base_policy") != config["base_policy"]):
        raise ValueError("Complete precision inventory differs from its published refinement")
    catalog = source.shards()
    if len(inventory["shards"]) != len(catalog) or expected.get("shards") != len(catalog):
        raise ValueError("Incomplete precision inventory")
    receipts = []
    for shard, upstream in zip(catalog, inventory["shards"], strict=True):
        with open_shard(mask_dir, q5_root, shard, q5_policy_sha) as reader:
            entry = reader.receipt
            if (upstream["number"] != shard.number or upstream["logical_sha256"] != entry["shard_sha256"]
                    or upstream["groups"] != entry["groups"] or upstream["sentences"] != entry["upstream"]):
                raise ValueError("Public mask disagrees with the upstream inventory")
            receipts.append(entry)
    totals = {k: sum(r[k] for r in receipts) for k in ("groups", "upstream", "excluded", "remaining")}
    if totals["upstream"] != inventory["sentences"] or totals["groups"] != inventory["groups"]:
        raise ValueError("Public mask totals disagree with the upstream inventory")
    decision = profile()
    proof = {"format": FORMAT, "source": source.REVISION, "policy_sha256": q5_policy_sha,
            "inventory_sha256": digest, "rule_sha256": decision["rule_sha256"],
            "profile_sha256": fingerprint(decision), "profile": decision, **totals, "shards": receipts}
    published = Path(mask_dir) / "proof.json"
    if published.is_file() and read(published) != proof:
        raise ValueError("Reconstructed public mask proof differs from its original publication")
    return proof


def collect(q5_root, mask_dir, *, workers=1, follow=False, limit=None, replay=False):
    if workers not in (1, 2) or limit is not None and limit < 1:
        raise ValueError("Use one or two source readers and a positive bounded shard limit")
    q5_root, mask_dir = Path(q5_root).resolve(), Path(mask_dir).resolve()
    if q5_root == mask_dir:
        raise ValueError("Use a separate private mask directory")
    configuration(q5_root, Q5)
    mask_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    if mask_dir.stat().st_mode & 0o077:
        raise ValueError("Mask checkpoints need a private directory")
    decision = profile()
    publish(mask_dir / "policy.json", {"format": FORMAT, "source": source.REVISION, "policy_sha256": Q5,
                                       "profile_sha256": fingerprint(decision), "profile": decision})
    catalog = source.shards()
    completed = set()
    newly_processed = 0
    with ThreadPoolExecutor(max_workers=workers) as pool:
        while len(completed) < len(catalog):
            batch = []
            for shard in catalog:
                n = shard.number
                if n in completed or not (q5_root / "provenance" / f"{n:03d}.json").is_file():
                    continue
                exists = (mask_dir / f"shard-{n:03d}.json").is_file()
                if (not exists or replay) and limit is not None and newly_processed >= limit:
                    continue
                if not exists or replay:
                    newly_processed += 1
                batch.append(shard)
            for row in pool.map(lambda sh: build_shard(mask_dir, q5_root, sh, Q5, replay=replay), batch):
                completed.add(row["shard"])
                print(json.dumps(row, sort_keys=True), flush=True)
            if len(completed) == len(catalog):
                break
            if not follow or limit is not None and newly_processed >= limit:
                return {"complete": False, "verified_shards": len(completed), "total_shards": len(catalog)}
            time.sleep(15)
    while not (q5_root / "refinement.json").is_file():
        if not follow:
            return {"complete": False, "verified_shards": len(completed), "awaiting_upstream_inventory": True}
        time.sleep(15)
    inventory = manifest._inventory(q5_root, Q5, False)
    proof = verify(mask_dir, q5_root, Q5, inventory)
    publish(mask_dir / "proof.json", proof)
    return {"complete": True, "verified_shards": len(completed), "upstream": proof["upstream"],
            "excluded": proof["excluded"], "proof_sha256": fingerprint(proof)}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("q5_root", type=Path)
    cli.add_argument("mask_dir", type=Path)
    cli.add_argument("--workers", type=int, choices=(1, 2), default=1)
    cli.add_argument("--follow", action="store_true")
    cli.add_argument("--limit", type=int)
    cli.add_argument("--replay", action="store_true", help="Recompute immutable completed masks from original sources")
    args = cli.parse_args()
    print(json.dumps(collect(**vars(args)), sort_keys=True), flush=True)
