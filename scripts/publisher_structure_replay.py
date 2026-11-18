"""Recheck reachable publisher layouts on their original, deterministic polished panels."""

import argparse
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

import audit_publisher_coverage as coverage
from publisher_body_html import classify_with_regions
from publisher_body_match import check_panel, strict_reader_route


def summarize(verified, first_pass):
    by_publisher = {}
    for kind, rows in sorted(verified.items()):
        tally = Counter()
        positive = defaultdict(set)
        confirmed_documents = set()
        for entries, surfaces, status, html, captured, url in rows:
            tally["public_documents"] += 1
            tally["public_occurrences"] += len(entries)
            tally["current_fetch/" + status] += 1
            for edition, page in (("current", html), ("exact_capture", captured)):
                if page is None:
                    continue
                marker, matches, regions = classify_with_regions(kind, page, surfaces, verified_layout=True)
                tally[f"{edition}_structure/{marker}"] += 1
                for entry, match, region in zip(entries, matches, regions, strict=True):
                    if match == "body" and not strict_reader_route(kind, url):
                        match = "unverified_reader_route"
                    tally[f"{edition}_occurrence/{match}"] += 1
                    if match == "body":
                        public_id = hashlib.sha256(entry.sentence_id.encode("ascii")).hexdigest()
                        positive[public_id].add(edition)
                        confirmed_documents.add(entry.row)
                    elif match == "outside_body":
                        tally[f"{edition}_outside/{region}"] += 1
        by_publisher[kind] = {"counts": dict(tally), "confirmed_documents": len(confirmed_documents),
                              "confirmed_sentence_id_sha256": {k: sorted(v) for k, v in sorted(positive.items())}}
    return {"source_revision": coverage.source.REVISION, "polished_policy": coverage.POLISHED,
            "kinds": sorted(verified), "sample_seed": coverage.SAMPLE_SEED,
            "publisher_check_utc_date": first_pass["publisher_check_utc_date"],
            "ordered_polished_sample_sha256": first_pass["ordered_polished_sample_sha256"],
            "ordered_public_fetches_sha256": first_pass["ordered_public_fetches_sha256"],
            "by_publisher": by_publisher}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("state", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--workers", type=int, choices=(1, 2), default=1)
    args = parser.parse_args()
    first, panel = coverage.scan(args.state, workers=args.workers, kinds=("alphapolis", "estar"))
    expected = {"alphapolis": (3, 4), "estar": (76, 156)}
    if any((first["url_counts"][k]["polished_documents"], first["url_counts"][k]["polished_occurrences"]) != v
           for k, v in expected.items()):
        raise ValueError("The original polished publisher populations differ")
    verified = defaultdict(list)
    def record(kind, entries, surfaces, status, html, captured, url):
        verified[kind].append((entries, surfaces, status, html, captured, url))
    initial = check_panel(panel, on_public=record)
    args.output.write_text(json.dumps(summarize(verified, initial), sort_keys=True, indent=2) + "\n")
