"""Replay the specialist detectors on a prior audit or a fresh frozen scan."""

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path

from draw_spam_sentence_audit import load, source_pages
from selection_manifest import _publish
from spam_specialists import REVIEW_ONLY, receipt, specialist_overlays


def overlaps(case, marks):
    return sorted(kind for kind, spans in marks.items()
                  if any(case["start"] < end and start < case["end"] for start, end in spans))


def collect(sample, reference_offers=()):
    frame = Path(sample["frame"])
    paths = sorted(frame.glob("scan-*.json.gz"))
    records = {p["row"]: p["record"] for p in source_pages(paths) if "record" in p}
    cases = sample["cases"]
    if any(case["row"] not in records for case in cases):
        raise ValueError("A sampled source row is missing from the frozen scan")
    pairs = load(frame / "discovery-pairs.json")
    return specialist_overlays(records, pairs, reference_offers, include_review=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sample", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--reference-offers", type=Path)
    args = parser.parse_args()
    sample = load(args.sample)
    offers = ()
    if args.reference_offers:
        reference = load(args.reference_offers)
        if sample["revision"] != reference["revision"]:
            raise ValueError("Specialist book references have a different FineWeb2 revision")
        offers = reference["offers"]
    evidence = collect(sample, offers)
    cases = []
    for case in sample["cases"]:
        matches = overlaps(case, evidence.get(case["row"], {}))
        cases.append({
            "index": case["index"], "row": case["row"],
            "independent_reject": bool(set(case["reasons"]) - {"source_evidence_required"}),
            "block": [kind for kind in matches if kind not in REVIEW_ONLY],
            "review": [kind for kind in matches if kind in REVIEW_ONLY],
        })
    payload = {
        "specialists": receipt(), "sample_sha256": hashlib.sha256(args.sample.read_bytes()).hexdigest(),
        "reference_offers_sha256": hashlib.sha256(args.reference_offers.read_bytes()).hexdigest()
        if args.reference_offers else None,
        "cases": cases,
    }
    _publish(args.output, (json.dumps(payload, ensure_ascii=False, indent=2) + "\n").encode())
    print(Counter(kind for case in cases for kind in case["block"] + case["review"]))


if __name__ == "__main__":
    main()
