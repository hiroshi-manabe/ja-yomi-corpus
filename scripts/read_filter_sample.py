"""Recover the current reviewed sample with complete original neighbors, without model inference."""

import argparse
import json
import re
from collections import Counter
from pathlib import Path

import representative_filter_sample as sample

APPROVAL_SHA256 = "2109d69a0f820929a1a6fbfe11a3688f24ba8c6d4e3c4ff9b61cc5e6838d4679"


def recover(approval, expected, cache=None):
    if (
        sample.fingerprint(approval) != expected
        or approval.get("format") != sample.FORMAT
        or approval.get("source_revision") != sample.source.REVISION
    ):
        raise ValueError("This is not the registered current review")
    groups = sample.sample_groups()
    if approval["source_groups"] != [list(g) for g in groups]:
        raise ValueError("Original source groups differ")
    examples = approval["examples"]
    wanted = {}
    counts = {arm: Counter() for arm in sample.ARM_SIZES}
    for j, item in enumerate(examples, 1):
        if (
            set(item) != sample.ITEM_FIELDS
            or item["example_id"] != f"Q{j:02d}"
            or not re.fullmatch(r"[0-9a-f]{64}", item["sentence_id_sha256"])
            or item["decision"] not in counts
            or item["quality"] not in sample.QUALITY_CODES.values()
            or item["sentence_id_sha256"] in wanted
        ):
            raise ValueError("Invalid reviewed identity or annotation")
        wanted[item["sentence_id_sha256"]] = item
        counts[item["decision"]][item["quality"]] += 1
    if counts != approval["panels"] or any(
        c.total() != approval["draw"][a]["count"] for a, c in counts.items()
    ):
        raise ValueError("Review counts differ")
    pages, _ = sample.read_originals(cache, groups)
    if (
        len(pages) != approval["source_pages"]
        or sample.fingerprint(sorted(pages)) != approval["source_rows_sha256"]
    ):
        raise ValueError("Source document identities differ")
    resolved = {}
    for row, record in pages.items():
        parts = list(sample.passage_methods.source_fragments(record["text"]))
        for i, fragment in enumerate(parts):
            digest = sample.identity(row, fragment)
            if digest in wanted:
                if digest in resolved or record["text"][fragment.start : fragment.end] != fragment.text:
                    raise ValueError("Duplicated or inconsistent original span")
                resolved[digest] = sample.expand(wanted[digest], record, parts, i)
    if resolved.keys() != wanted.keys():
        raise ValueError("A reviewed center is missing from the original source groups")
    ordered = [resolved[digest] for digest in wanted]
    if sample.fingerprint(ordered) != approval["context_sha256"]:
        raise ValueError("Original center or adjacent source text differs")
    return {**approval, "examples": ordered}


def markdown(data):
    from filter_sample_markdown import literal

    lines = [
        "# Japanese sentence-filter sample",
        "",
        "The filter decisions and the independent linguistic judgments are shown in the original mixed review order. Each entry includes its full available neighboring fragments.",
        "",
    ]
    for item in data["examples"]:
        lines.append(f"## {item['example_id']} · {item['decision']} · {item['quality']}")
        lines.append("")
        for key, label in (
            ("source_host", "Source"),
            ("previous", "Before"),
            ("text", "Sentence"),
            ("next", "After"),
        ):
            lines.append(f"- **{label}**　{literal(item[key]) or '—'}")
        lines.append("")
    return ("\n".join(lines).rstrip() + "\n").encode()


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--manifest", type=Path, default=sample.DEFAULT)
    cli.add_argument("--cache", type=Path, help="Optional checked original FineWeb2 group cache")
    cli.add_argument("--output", type=Path, required=True)
    cli.add_argument("--markdown", type=Path)
    args = cli.parse_args()
    paths = [args.manifest, args.output] + ([args.markdown] if args.markdown else [])
    if len({p.resolve() for p in paths}) != len(paths):
        cli.error("Use separate manifest and output paths")
    data = recover(json.loads(args.manifest.read_bytes()), APPROVAL_SHA256, args.cache)
    sample.private_output(args.output, sample.manifest.canonical(data) + b"\n")
    if args.markdown:
        sample.private_output(args.markdown, markdown(data))
    print(f"Recovered {len(data['examples'])} verified centers and their original neighbors.")


if __name__ == "__main__":
    main()
