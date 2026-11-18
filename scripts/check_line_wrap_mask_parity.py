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
        byrow = {}
        for ordinal, entry in enumerate(entries):
            byrow.setdefault(entry.row, []).append((ordinal, entry))
        if (geo.first_row, geo.rows) != (start, size):
            raise ValueError("Group geometry differs")
        found = 0
        with mask.TextShardReader(shard) as reader:
            if geo != reader.groups[group]:
                raise ValueError("Pinned source geometry differs")
            for row, record in reader.rows(group):
                items = byrow.pop(row, ())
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
                if decision.excluded_ordinals(text, items) != expected:
                    raise ValueError("Optimized ordinal list differs from literal replay")
                found += len(expected)
        if byrow:
            raise ValueError("Incomplete source replay")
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
    args = cli.parse_args()
    args.output.write_text(json.dumps(measure(args.q5_root), indent=2, sort_keys=True) + "\n")
