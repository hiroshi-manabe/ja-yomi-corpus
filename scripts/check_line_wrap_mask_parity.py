"""Bounded comparison of the optimized and literal boundary rule on saved production occurrences."""
import argparse
import json
from collections import Counter
from pathlib import Path

import audit_final_selection as audit
import line_wrap_enriched_frame as frame
import line_wrap_mask as mask
import line_wrap_profile as decision
import passage_methods
import privacy_context
import selection_manifest as manifest
import source_snapshot as source


def literal_omissions(reader, group, entries, *, check_fast_path=False):
    if group != reader.groups[group.number]:
        raise ValueError("Pinned source geometry differs")
    by_row = {}
    for ordinal, entry in enumerate(entries):
        by_row.setdefault(entry.row, []).append((ordinal, entry))
    removed = []
    visited = 0
    for row, record in reader.rows(group.number):
        if row != group.first_row + visited:
            raise ValueError("Original source rows are out of order")
        visited += 1
        items = by_row.pop(row, ())
        if not items:
            continue
        text = record["text"]
        parts = list(passage_methods.source_fragments(text))
        hidden = privacy_context.withheld_fragment_indices(text, parts)
        positions = {(part.start, part.end): i for i, part in enumerate(parts)}
        expected = []
        for ordinal, entry in items:
            try:
                entry.recover(text)
            except ValueError:
                raise ValueError("Saved precision text differs") from None
            if decision.flags(parts, hidden, positions[entry.start, entry.end], text):
                expected.append(ordinal)
        if check_fast_path and decision.excluded_ordinals(text, items) != expected:
            raise ValueError("Optimized ordinal list differs from literal replay")
        removed.extend(expected)
    if visited != group.rows or by_row:
        raise ValueError("Incomplete source replay")
    return removed


def check_saved(q5_root, mask_directory, number):
    shard = source.shards()[number]
    totals = Counter()
    with (mask.open_shard(mask_directory, q5_root, shard, mask.Q5) as compiled,
          manifest.ShardManifest(q5_root, shard, mask.Q5, readonly=True) as saved,
          mask.TextShardReader(shard) as reader):
        for group, entries, _, phase in saved.blocks(with_disposition=True):
            if phase != "assessed":
                continue
            omitted = set(literal_omissions(reader, group, entries))
            expected = [entry for rank, entry in enumerate(entries) if rank not in omitted]
            if compiled.for_group(group, entries) != expected:
                raise ValueError("Committed boundary mask differs from literal source replay")
            totals.update(assessed_groups=1, assessed_documents=group.rows,
                          saved_occurrences=len(entries), matching_occurrences=len(omitted))
        receipt = compiled.receipt
    if totals["matching_occurrences"] != receipt["excluded"] or totals["saved_occurrences"] != receipt["upstream"]:
        raise ValueError("Checked counts differ from the published shard receipt")
    return {"source": source.REVISION, "policy_sha256": mask.Q5, "shard": number,
            "profile_sha256": mask.fingerprint(mask.profile()), "q5_logical_sha256": receipt["shard_sha256"],
            "mask_root_sha256": receipt["root_sha256"], "ordinal_mismatches": 0, **totals}


def measure(q5_root):
    settings = mask.configuration(q5_root, mask.Q5)
    fixed = sorted(frame.load_plan()["groups"], key=lambda g: frame.rank("production-parity", g[0], g[1]))[:24]
    counts = Counter()
    catalog = source.shards()
    for n, group, start, size in fixed:
        shard = catalog[n]
        if group == audit.frame_group(shard, settings, final=True)[0]:
            raise ValueError("Reserved audit group")
        with manifest.ShardManifest(q5_root, shard, mask.Q5, readonly=True) as saved:
            mask.verified_parent(q5_root, shard, saved, settings)
            geo, entries = audit.block(saved, group)
        if (geo.first_row, geo.rows) != (start, size):
            raise ValueError("Group geometry differs")
        with mask.TextShardReader(shard) as reader:
            found = len(literal_omissions(reader, geo, entries, check_fast_path=True))
        counts["groups"] += 1
        counts["groups_with_match" if found else "groups_without_match"] += 1
        counts["saved_occurrences"] += len(entries)
        counts["matching_occurrences"] += found
        if counts["groups_with_match"] and counts["groups_without_match"]:
            break
    return {"source": source.REVISION, "policy_sha256": mask.Q5, "profile_sha256": mask.fingerprint(mask.profile()),
            "frame_sha256": frame.load_plan()["groups_sha256"], "max_groups": 24,
            "ordinal_mismatches": 0, **counts}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("q5_root", type=Path)
    cli.add_argument("--output", type=Path, required=True)
    cli.add_argument("--mask-directory", type=Path, help="Compare a compiled shard with literal source replay")
    cli.add_argument("--shard", type=int, choices=range(175), metavar="0..174")
    args = cli.parse_args()
    if (args.mask_directory is None) != (args.shard is None):
        cli.error("--mask-directory and --shard are used together")
    result = (check_saved(args.q5_root, args.mask_directory, args.shard)
              if args.mask_directory is not None else measure(args.q5_root))
    args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
