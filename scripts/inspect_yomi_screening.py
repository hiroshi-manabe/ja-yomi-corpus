"""Show a rolling-queue document's source excerpts and screening records locally."""

import argparse
import json
from pathlib import Path


DEFAULT_QUEUE = (Path(__file__).resolve().parents[1] /
                 "local-data/diagnostics/reading-api-pilot/rolling-reselected-001-300")


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("document", type=int, help="Document number displayed in the review queue")
    parser.add_argument("--sentence", type=int, help="Only show the selected sentence with this ID")
    parser.add_argument("--receipts-only", action="store_true", help="Show decisions without source excerpts")
    parser.add_argument("--queue", type=Path, default=DEFAULT_QUEUE)
    args = parser.parse_args()
    for manifest in sorted(args.queue.glob("group-*/numbering.json")):
        entry = next((row for row in load(manifest) if row["display_number"] == args.document), None)
        if entry is not None:
            break
    else:
        parser.error(f"Document {args.document} was not found in {args.queue}")
    group = manifest.parent
    numbers = entry["sentences"]
    if args.sentence is not None:
        if args.sentence not in numbers:
            parser.error(f"Sentence {args.sentence} is not in document {args.document}")
        numbers = [args.sentence]
    receipts = group / "receipts" / str(entry["number"])
    print(f"Document {args.document} · internal ID {entry['number']}")
    for name in ("00-privacy.json", "00-content.json", "00-content-recheck.json"):
        path = receipts / name
        if path.is_file():
            print(name)
            print(json.dumps(load(path), ensure_ascii=False, indent=2))
    if args.receipts_only:
        return
    rows = {row["number"]: row["text"] for row in load(group / "sentences.json")["rows"]}
    for number in numbers:
        print(f"{number}\t{rows[number]}")


if __name__ == "__main__":
    main()
