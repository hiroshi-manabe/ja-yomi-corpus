"""Prepare a private reading-annotation batch from pinned LLM-jp pilot draws."""

import argparse
import gzip
import hashlib
import json
from pathlib import Path

from sample_fineweb2_benchmark import genre_hint
from selection_manifest import _publish


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("draws", type=Path, nargs="+")
    parser.add_argument("--revision", required=True, help="Revision used to produce the draws")
    args = parser.parse_args()
    batch = {}
    for path in args.draws:
        for record in json.loads(path.read_text(encoding="utf-8")):
            if record["source"] != "LLM-jp":
                continue
            if record.get("source_revision", args.revision) != args.revision:
                parser.error(f"Source revision in {path} differs from --revision")
            location = ("record_in_group", "start", "end")
            keys = ("path", "group", "url", "previous", "text", "next")
            if all(key in record for key in location):
                keys += location
            source_key = [args.revision, *(record[key] for key in keys)]
            identifier = hashlib.sha256(json.dumps(source_key, ensure_ascii=False).encode()).hexdigest()
            context = " ".join(record[key] for key in ("previous", "text", "next"))
            batch[identifier] = dict(
                record,
                source_revision=args.revision,
                source_record_id=identifier,
                genre_hint=record.get("genre_hint") or genre_hint(record["host"], context, ""),
            )
    if not batch:
        parser.error("The supplied draws contain no LLM-jp rows")
    args.output.mkdir(parents=True, exist_ok=True)
    data = "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in batch.values())
    _publish(args.output / "llm-jp-input.jsonl.gz", gzip.compress(data.encode(), mtime=0))
    _publish(args.output / "llm-jp-preview-ids.json", (json.dumps(list(batch)) + "\n").encode())
    print(f"Prepared {len(batch)} LLM-jp records")


if __name__ == "__main__":
    main()
