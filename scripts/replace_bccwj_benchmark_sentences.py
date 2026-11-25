"""Apply a reviewed, same-register replacement manifest to the BCCWJ draw."""
import argparse
from collections import Counter
import gzip
import hashlib
import json
import os
from pathlib import Path
import tempfile

from bccwj_benchmark_shortlist import unresolved
from sample_bccwj_benchmark import CAP, occurrence, QUOTAS


def records(path):
    with gzip.open(path, "rt", encoding="utf-8") as stream:
        for line in stream:
            yield json.loads(line)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("previous", type=Path)
    parser.add_argument("shortlist", type=Path)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    edits = json.loads(args.manifest.read_bytes())
    replacements = {tuple(item["removed"]): tuple(item["replacement"]) for item in edits}
    requested = set(replacements.values())
    if len(requested) != len(replacements) or len(replacements) != len(edits):
        raise ValueError("Replacement identities must be unique")
    lookup = {occurrence(r): r for r in records(args.shortlist) if occurrence(r) in requested}
    if lookup.keys() != requested:
        raise ValueError("A reviewed replacement is absent from the shortlist")
    output, applied = [], set()
    for r in records(args.previous):
        key = occurrence(r)
        if key in replacements:
            new = lookup[replacements[key]]
            if new["register"] != r["register"] or unresolved(new):
                raise ValueError("Replacement is not reading-complete in the same register")
            output.append(new)
            applied.add(key)
        else:
            if key in requested:
                raise ValueError("A replacement was already present in the draw")
            output.append(r)
    counts = Counter(r["register"] for r in output)
    excerpts = Counter(r["sample"] for r in output)
    if (applied != replacements.keys() or counts != QUOTAS or max(excerpts.values()) > CAP
            or len({r["text"] for r in output}) != len(output)):
        raise ValueError("Replacements violated the draw constraints")
    summary = {"sentences": len(output), "replaced": len(applied), "registers": dict(counts),
               "replaced_by_register": dict(Counter(item["register"] for item in edits)),
               "distinct_excerpts": len(excerpts), "largest_excerpt_contribution": max(excerpts.values()),
               "ordered_sample_sha256": hashlib.sha256("\n".join(
                   f"{r['sample']}:{r['original_start']}" for r in output
               ).encode()).hexdigest()}
    with tempfile.TemporaryDirectory(dir=args.output) as staging:
        path = Path(staging) / "bccwj-7000.jsonl.gz"
        with gzip.open(path, "wt", encoding="utf-8", compresslevel=3) as stream:
            for r in output:
                print(json.dumps(r, ensure_ascii=False, separators=(",", ":")), file=stream)
        path.chmod(0o600)
        os.link(path, args.output / path.name)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
