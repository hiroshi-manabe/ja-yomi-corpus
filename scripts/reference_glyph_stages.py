"""Compare exact spellings on one predetermined FineWeb2 group per production shard."""
import argparse
import hashlib
import json
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from audit_final_selection import block, policy as load_policy
from compare_precision_coverage import SEED, group_number
from coverage_final import site_hash
from projected_parquet import ProjectedShardReader
import selection_manifest as manifest
import source_snapshot as source
from precision_preflight import PRECISION
from site_concentration import digest


GLYPHS = ("摑", "掴", "鉉")
DOCS = Path(__file__).resolve().parents[1] / "docs"


class Counts:
    def __init__(self):
        self.documents = self.units = 0
        self.occurrences = Counter()
        self.hit_units = Counter()
        self.hit_pages = Counter()
        self.sites = defaultdict(set)

    def page(self, units, url):
        self.documents += bool(units)
        self.units += len(units)
        hits = set()
        for unit in units:
            for glyph in GLYPHS:
                count = unit.count(glyph)
                if count:
                    self.occurrences[glyph] += count
                    self.hit_units[glyph] += 1
                    hits.add(glyph)
        if hits:
            self.hit_pages.update(hits)
            site = site_hash(url)
            if site is not None:
                for glyph in hits:
                    self.sites[glyph].add(site)

    def merge(self, other):
        self.documents += other.documents
        self.units += other.units
        self.occurrences.update(other.occurrences)
        self.hit_units.update(other.hit_units)
        self.hit_pages.update(other.hit_pages)
        for glyph, sites in other.sites.items():
            self.sites[glyph].update(sites)

    def report(self):
        return {"documents": self.documents, "units": self.units, "forms": {
            glyph: {"occurrences": self.occurrences[glyph], "matching_units": self.hit_units[glyph],
                    "matching_documents": self.hit_pages[glyph], "distinct_known_sites": len(self.sites[glyph])}
            for glyph in GLYPHS}}


def measure(shard, settings, stages):
    number = group_number(shard, settings)
    by_stage = {}
    binding = []
    totals = {"original_pages": Counts()}
    previous = None
    with ProjectedShardReader(shard) as reader:
        group = reader.groups[number]
        for name, path, policy in stages:
            with manifest.ShardManifest(path, shard, policy, readonly=True) as db:
                stored_group, entries = block(db, number)
            if group != stored_group or (previous is not None and not set(entries) <= previous):
                raise ValueError("Stored decisions disagree on the source or upstream membership")
            previous = set(entries)
            raw, count = manifest._encode(group, entries)
            binding.append([name, count, hashlib.sha256(raw).hexdigest()])
            by_row = defaultdict(list)
            for entry in entries:
                by_row[entry.row].append(entry)
            by_stage[name] = by_row
            totals[name] = Counts()
        for row, record in reader.rows(number, columns=("text", "url")):
            if row != group.first_row + totals["original_pages"].documents:
                raise ValueError("Source row order disagrees with the stored group")
            text, url = record["text"], record["url"]
            totals["original_pages"].page([text], url)
            for name, by_row in by_stage.items():
                try:
                    surfaces = [e.recover(text) for e in by_row.pop(row, ())]
                except ValueError:
                    raise ValueError("An occurrence differs from its pinned source") from None
                totals[name].page(surfaces, url)
    if totals["original_pages"].documents != group.rows or any(by_stage.values()):
        raise ValueError("Incomplete group")
    return totals, [shard.number, number, group.rows, binding]


def load_stages(state):
    upstream = json.loads((DOCS / "guarded-polished-frame.json").read_bytes())
    guarded = state / "candidate-02/candidates"
    if not guarded.is_dir():
        guarded = state / "guarded"
    paths = [("guarded", guarded, upstream["guarded"]["policy_sha256"]),
             ("polished", state / "candidate-04-polished/candidates", upstream["polished"]["policy_sha256"]),
             ("precision", state / "candidate-05-precision/candidates", PRECISION)]
    stages = []
    for name, path, expected in paths:
        settings, policy = load_policy(path)
        if policy != expected or settings["source"] != source.REVISION:
            raise ValueError("Unexpected source or policy")
        stages.append((name, path, policy))
    return settings, stages


def assess(state, precision_shards, workers):
    settings, stages = load_stages(state)
    catalog = source.shards()
    if not 1 <= precision_shards <= len(catalog) or workers < 1:
        raise ValueError("Choose a positive number of available shards and readers")
    for shard in catalog[:precision_shards]:
        if not (stages[-1][1] / "provenance" / f"{shard.number:03d}.json").is_file():
            raise ValueError("Precision has not finished the requested prefix")

    def check(shard):
        return measure(shard, settings, stages if shard.number < precision_shards else stages[:2])

    all_shards, prefix = defaultdict(Counts), defaultdict(Counts)
    ordered = []
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for shard, (totals, binding) in zip(catalog, pool.map(check, catalog), strict=True):
            ordered.append(binding)
            for name, counts in totals.items():
                if name != "precision":
                    all_shards[name].merge(counts)
                if shard.number < precision_shards:
                    prefix[name].merge(counts)
    guarded = json.loads((DOCS / "site-concentration-guarded-all-shards.json").read_bytes())
    if (digest([r[:3] + [r[3][:1]] for r in ordered]) != guarded["ordered_groups_and_decisions_sha256"]
            or all_shards["original_pages"].documents != guarded["source_documents"]["total"]
            or all_shards["guarded"].units != guarded["stages"]["guarded"]["sentences"]["total"]):
        raise ValueError("Source groups and guarded decisions differ from the completed site comparison")
    return {"source": source.REVISION, "group_seed": SEED,
            "policies": {name: policy for name, _, policy in stages}, "shards": len(catalog),
            "precision_prefix_shards": precision_shards, "ordered_groups_and_decisions_sha256": digest(ordered),
            "units": "full pages at source and selected sentence occurrences at each subsequent stage",
            "full_matched_frame": {k: v.report() for k, v in all_shards.items()},
            "same_prefix_including_precision": {k: v.report() for k, v in prefix.items()}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("state", type=Path)
    parser.add_argument("--precision-shards", type=int, required=True)
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = assess(args.state, args.precision_shards, args.workers)
    manifest._publish(args.output, json.dumps(result, sort_keys=True, indent=2, ensure_ascii=False).encode() + b"\n")
