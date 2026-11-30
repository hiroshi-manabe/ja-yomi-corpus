"""Export local examples where API boundary edits challenge an explicit Sudachi B split."""
import argparse
import csv
import json
from pathlib import Path


def examples(receipt):
    result = json.loads(receipt.read_bytes())
    if receipt.name == "08-skip-restore.json":
        result = result.get("correction", {})
    for row in result.get("rows", ()):
        for number, round_ in enumerate(row["rounds"], 1):
            for attempt in [*round_.get("validation_retries", ()), round_]:
                proposal = attempt.get("proposal") or {}
                evidence = attempt.get("dictionary_overrides")
                if evidence is None:
                    evidence = [
                        dict(span=item["span"], outcome="blocked")
                        for item in attempt.get("blocked", ())
                        if item["reason"] == "dictionary_supported_b_split"
                    ]
                for item in evidence:
                    start, end = item["span"]
                    yield dict(receipt=str(receipt), sentence=row["number"], round=number,
                               outcome=item["outcome"], surface=row["text"][start:end], start=start, end=end,
                               removed_cuts=",".join(map(str, item.get("removed_cuts", ()))),
                               dictionary_split="｜".join(item.get("split", ())), reading=item.get("reading", ""),
                               before="｜".join(proposal.get("before", ())), after="｜".join(proposal.get("after", ())),
                               text=row["text"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipts", type=Path, help="A correction receipt or a directory of receipts")
    parser.add_argument("output", type=Path, help="New local TSV file")
    args = parser.parse_args()
    receipts = [args.receipts] if args.receipts.is_file() else sorted(
        file for name in ("03-correction.json", "08-skip-restore.json") for file in args.receipts.rglob(name)
    )
    if not receipts:
        parser.error("No correction receipts found")
    fields = ("receipt", "sentence", "round", "outcome", "surface", "start", "end", "removed_cuts",
              "dictionary_split", "reading", "before", "after", "text")
    with args.output.open("x", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fields, delimiter="\t")
        writer.writeheader()
        writer.writerows(example for receipt in receipts for example in examples(receipt))


if __name__ == "__main__":
    main()
