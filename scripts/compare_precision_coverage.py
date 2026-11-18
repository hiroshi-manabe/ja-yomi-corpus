"""Compare two saved production stages against equal-volume thinning on the same source groups."""
import argparse
import hashlib
import json
import random
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from statistics import median

from audit_final_selection import block, policy
from coverage_final import MATCHED_FORM_PROBES, TRACKED_REFERENCE, forms, site_hash
from precision_policy import PrecisionPolicy, rule_hashes
from projected_parquet import ProjectedShardReader
import selection_manifest as manifest
import source_snapshot as source

SEED = 20261119730
CONTROLS = 16
REFERENCE = set(TRACKED_REFERENCE)
MARKERS = sorted({*REFERENCE, *("probe/" + name for name in MATCHED_FORM_PROBES)})


def group_number(shard, settings):
    frame = manifest.expected_frame(settings, shard)

    def rank(number):
        key = f"{SEED}:{shard.number}:{number}".encode()
        return hashlib.blake2b(key, digest_size=16).digest()

    return min(frame, key=rank)


@dataclass
class Page:
    site: str | None
    markers: list
    kept: list


@dataclass
class Counts:
    sentences: int = 0
    documents: int = 0
    markers: Counter = field(default_factory=Counter)
    sites: dict = field(default_factory=lambda: defaultdict(set))

    def add(self, page, indices):
        self.documents += bool(indices)
        self.sentences += len(indices)
        for i in indices:
            for marker in page.markers[i]:
                self.markers[marker] += 1
                if page.site:
                    self.sites[marker].add(page.site)

    def support(self, marker):
        return [self.markers[marker], len(self.sites.get(marker, ()))]


def observe(pages, before, after, controls, shard, group):
    by_size = defaultdict(list)
    for page in pages:
        before.add(page, range(len(page.markers)))
        after.add(page, page.kept)
        by_size[len(page.markers)].append(page)
    for trial, control in enumerate(controls):
        rng = random.Random(f"matched-precision-v1:{source.REVISION}:{SEED}:{shard}:{group}:{trial}")
        for size in sorted(by_size):
            bucket = by_size[size]
            counts = [len(page.kept) for page in bucket]
            rng.shuffle(counts)
            for page, count in zip(bucket, counts, strict=True):
                control.add(page, rng.sample(range(size), count))


def read_pages(old, new, privacy, shard, group):
    old_group, originals = block(old, group)
    new_group, survivors = block(new, group)
    if old_group != new_group or not set(survivors).issubset(originals):
        raise ValueError("Stored production stages disagree on the source or occurrence membership")
    rows = defaultdict(list)
    for entry in originals:
        rows[entry.row].append(entry)
    survivors = set(survivors)
    pages = []
    referrals = 0
    with ProjectedShardReader(shard) as reader:
        if reader.groups[group] != old_group:
            raise ValueError("Saved study group differs from the pinned source")
        for row, record in reader.rows(group, columns=("text", "url")):
            entries = rows.pop(row, ())
            if not entries:
                continue
            text = record["text"]
            kept = [i for i, entry in enumerate(entries) if entry in survivors]
            if privacy.privacy_hold(text):
                if kept:
                    raise ValueError("A source held for privacy appears in the production selection")
                referrals += 1
                continue
            markers = []
            for entry in entries:
                try:
                    surface = entry.recover(text)
                except ValueError:
                    raise ValueError("A stored occurrence failed source verification") from None
                labels = REFERENCE.intersection(forms(surface))
                labels.update("probe/" + key for key, pattern in MATCHED_FORM_PROBES.items() if pattern.search(surface))
                markers.append(labels)
            pages.append(Page(site_hash(record["url"]), markers, kept))
    if rows:
        raise ValueError("Source did not supply every selected row")
    return pages, referrals, old_group.rows


def marker_comparison(key, before, after, controls):
    sentence_counts, site_counts = zip(*(arm.support(key) for arm in controls))
    return {
        "before": before.support(key),
        "after": after.support(key),
        "control_median": [median(sentence_counts), median(site_counts)],
        "control_min": [min(sentence_counts), min(site_counts)],
        "control_max": [max(sentence_counts), max(site_counts)],
    }


def assess(before_dir, after_dir, numbers):
    old_config, old_policy = policy(before_dir)
    new_config, new_policy = policy(after_dir)
    if (new_config.get("method") != "precision_refinement" or new_config["source"] != source.REVISION
            or new_config["base_policy"] != old_policy or new_config["frame_recipe"] != old_config["frame_recipe"]
            or new_config["rules_sha256"] != rule_hashes()):
        raise ValueError("The saved stages and local precision rules must match")
    before, after = Counts(), Counts()
    controls = [Counts() for _ in range(CONTROLS)]
    privacy = PrecisionPolicy(None)
    catalog = source.shards()
    selected = list(range(len(catalog))) if numbers is None else sorted(set(numbers))
    if not selected or selected[0] < 0 or selected[-1] >= len(catalog):
        raise ValueError("Choose valid source shards")
    referrals = input_rows = 0
    for number in selected:
        shard = catalog[number]
        group = group_number(shard, new_config)
        with (manifest.ShardManifest(before_dir, shard, old_policy, readonly=True) as old,
              manifest.ShardManifest(after_dir, shard, new_policy, readonly=True) as new):
            pages, n_held, n_rows = read_pages(old, new, privacy, shard, group)
        observe(pages, before, after, controls, number, group)
        referrals += n_held
        input_rows += n_rows
    if any((arm.sentences, arm.documents) != (after.sentences, after.documents) for arm in controls):
        raise ValueError("Uniform control volumes differ from the actual selection")
    return {
        "source_revision": source.REVISION, "before_policy": old_policy, "after_policy": new_policy,
        "seed": SEED, "shards": selected, "source_rows": input_rows,
        "held_pages_excluded_from_all_arms": referrals,
        "before": {"documents": before.documents, "sentences": before.sentences},
        "after_and_each_control": {"documents": after.documents, "sentences": after.sentences},
        "control_draws": len(controls), "marker_columns": ["sentences_containing_marker", "coarse_sites"],
        "markers": {key: marker_comparison(key, before, after, controls) for key in MARKERS},
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    parser.add_argument("--shards", type=int, nargs="+", help="Default: one study group from every shard")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = assess(args.before, args.after, args.shards)
    manifest._publish(args.output, json.dumps(result, ensure_ascii=False, sort_keys=True, indent=2).encode()+b"\n")
