"""Replay candidate expressive endings against pinned source and the assembly's release checks."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path

import assemble_selection
import audit_colloquial_spellings as spelling
import audit_final_selection as audit
import line_wrap_mask
import line_wrap_validation_frame as frame
import precision_preflight as preflight
import selection_manifest as manifest
import source_snapshot as source
import tutoring_reuse

ROOT = Path(__file__).resolve().parents[1]
EARLIER_WEB_COLLECTIONS = ("genre", "qualified-topic", "spelling")


def verify(state, path, model_directory=None):
    q5 = state / "candidate-05-precision/candidates"
    evidence = json.loads(path.read_bytes())
    by_row = defaultdict(list)
    for item in evidence["entries"]:
        by_row[item["row"]].append(item)
    if not set(by_row) <= frame.reserved_rows():
        raise ValueError("A candidate lies outside the previously reserved source frame")

    counts = Counter()
    sites = defaultdict(set)
    for row, record in source.selected_rows(by_row, ("text",)):
        text = record["text"]
        for item in by_row[row]:
            entry = manifest.Entry.from_text(row, item["start"], item["end"], text)
            if entry.digest.hex() != item["digest"]:
                raise ValueError("Candidate surface does not reproduce")
            observed = set(spelling.RARE).intersection(spelling.labels(entry.recover(text)))
            if observed != {item["spoken_ending"]}:
                raise ValueError("Candidate lacks the declared utterance-final spelling")
            counts[item["spoken_ending"]] += 1
            sites[item["spoken_ending"]].add(item["source_site_sha256"])

    earlier_paths = [ROOT / "docs" / f"{name}-supplements.json" for name in EARLIER_WEB_COLLECTIONS]
    earlier = assemble_selection.load_supplements(earlier_paths)
    merged = assemble_selection.load_supplements([*earlier_paths, path])
    if len(merged["entries"]) != len(earlier["entries"]) + len(evidence["entries"]):
        raise ValueError("Proposed occurrences duplicate each other or the earlier web additions")
    policy = preflight.PRECISION
    located, _ = assemble_selection._resolve_supplements(
        path, q5, policy,
        model_directory=model_directory or state / "models/rinna-gpt2-xsmall-int8",
        boundary_flags=line_wrap_mask.flags,
        locality_rules=tutoring_reuse.load_registry(),
    )
    already_selected = 0
    for (shard, group), entries in located.items():
        with manifest.ShardManifest(q5, source.shards()[shard], policy, readonly=True) as saved:
            _, original = audit.block(saved, group)
            already_selected += len(set(entries).intersection(original))
    accepted = sum(map(len, located.values()))
    if sum(counts.values()) != accepted or accepted != len(evidence["entries"]):
        raise ValueError("The source replay missed an entire candidate occurrence")
    return {
        "source": source.REVISION,
        "q5_policy_sha256": policy,
        "evidence_sha256": preflight.fingerprint(evidence),
        "forms": dict(counts),
        "sites_per_form": {name: len(values) for name, values in sites.items()},
        "coarse_sites": len(set().union(*sites.values())),
        "documents": len(by_row),
        "already_selected_q5": already_selected,
        "earlier_supplements_compared": len(earlier["entries"]),
        "assembly_verified": accepted,
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("state", type=Path)
    cli.add_argument("evidence", type=Path)
    cli.add_argument("--model-directory", type=Path)
    args = cli.parse_args()
    print(json.dumps(verify(args.state, args.evidence, args.model_directory), sort_keys=True, indent=2))
