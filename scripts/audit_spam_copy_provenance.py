"""Audit publisher recovery using local cross-page copy references and source evidence."""

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import random

from draw_spam_precision_audit import RelatedSources, rejection_population, site_host
from draw_spam_sentence_audit import load, source_pages
from selection_manifest import _publish
from spam_audit_patterns import AuditPatterns
from spam_copy_provenance import CopyIndex, copy_decision, credited_section, positive_source, receipt
from spam_source_evidence import SourceEvidence
from spam_specialists import specialist_overlays


def checkpoint_paths(frames):
    return sorted({path for frame in frames for path in frame.glob("scan-*.json.gz")})


def reference_records(paths):
    for i, page in enumerate(source_pages(paths), 1):
        if i % 40000 == 0:
            print(f"Scanned {i:,} cached pages", flush=True)
        if "record" in page:
            yield page["row"], page["record"]


def eligible_rejections(frame, references, scopes):
    frozen = load(frame / "frozen.json")
    if frozen != load(frame / "receipt.json")["frozen"] or "source_evidence" in frozen:
        raise ValueError("Expected an intact scan from before the publisher check")
    revision = frozen["revision"]
    return list(rejection_population(frame, AuditPatterns(references, revision),
                                     SourceEvidence(scopes, revision)))


def scan_frames(frames, reference_frames, references, scopes, offers, *, partial=False):
    pools = {frame: eligible_rejections(frame, references, scopes) for frame in frames}
    targets = {row: record for pool in pools.values() for row, _, _, _, record in pool}
    index = CopyIndex(targets, partial=partial)
    print(f"Indexed {len(targets):,} candidate pages", flush=True)
    peers = index.match(reference_records(checkpoint_paths([*reference_frames, *frames])))
    decisions = {row: copy_decision(record, peers.get(row, ()), len(index.samples[row]))
                 for row, record in targets.items()}
    groups = RelatedSources()
    specialists = {}
    for frame in frames:
        pairs = load(frame / "discovery-pairs.json")
        for pair in pairs:
            left, right = pair["a"], pair["b"]
            groups.join(f"page:{left['row']}", f"page:{right['row']}")
        records = dict(reference_records(checkpoint_paths([frame])))
        specialists.update(specialist_overlays(records, pairs, offers, include_review=True))
    for row, record in targets.items():
        if host := site_host(record["url"]):
            groups.join(f"page:{row}", f"host:{host}")
        for peer in peers.get(row, ()):
            groups.join(f"page:{row}", f"page:{peer['row']}")
    positive = {row: positive_source(record, decisions[row])
                for row, record in targets.items()}
    results = {}
    for frame, pool in pools.items():
        cases = []
        for row, start, end, reasons, record in pool:
            pattern_hits = [pattern for pattern, spans in specialists.get(row, {}).items()
                            if any(start < hi and lo < end for lo, hi in spans)]
            hard = bool(set(reasons) - {"source_evidence_required"})
            policy = None
            if not hard and not pattern_hits:
                policy = positive[row]
                if not policy and peers.get(row) and credited_section(record, start, end, peers[row]):
                    policy = "verified_credited_section"
            cases.append({
                "row": row, "start": start, "end": end, "reasons": reasons,
                "group": groups.root(f"page:{row}"), "url": record["url"],
                "dump": record["dump"], "text": record["text"][start:end],
                "before": record["text"][max(0, start - 180):start],
                "after": record["text"][end:end + 180],
                "specialist_hits": sorted(pattern_hits), "copy": decisions[row], "restore": policy,
            })
        results[frame] = cases
    return results, peers, index.reference_rows


def grouped_sample(cases, count, seed, exclude_hosts, exclude_groups, max_per_group):
    groups = Counter()
    withheld = {c["group"] for c in cases if site_host(c["url"]) in exclude_hosts} | exclude_groups
    shuffled = random.Random(seed).sample(cases, len(cases))
    selected = []
    for candidate in shuffled:
        group = candidate["group"]
        if group in withheld or groups[group] >= max_per_group:
            continue
        groups[group] += 1
        selected.append({**candidate, "index": len(selected) + 1, "split": "heldout"})
        if len(selected) == count:
            break
    return selected


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--random-frame", type=Path, required=True)
    parser.add_argument("--restored-frame", type=Path)
    parser.add_argument("--reference-frame", type=Path, action="append", default=[])
    parser.add_argument("--prior-draw", type=Path, action="append", default=[])
    parser.add_argument("--spam-references", type=Path, required=True)
    parser.add_argument("--source-scopes", type=Path, required=True)
    parser.add_argument("--book-offers", type=Path, required=True)
    parser.add_argument("--random-count", type=int, default=400)
    parser.add_argument("--restored-count", type=int, default=200)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--partial", action="store_true", help="Also compare long exact fragments of edited clauses")
    args = parser.parse_args()
    if args.random_count < 1 or args.restored_count < 1:
        parser.error("Sample sizes must be positive")
    scopes, references, book = (load(path) for path in (args.source_scopes, args.spam_references, args.book_offers))
    if len({scopes["revision"], references["revision"], book["revision"]}) != 1:
        raise ValueError("Reference files use different source revisions")
    frames = [args.random_frame]
    if args.restored_frame:
        frames.append(args.restored_frame)
    pools, peers, reference_rows = scan_frames(
        frames, args.reference_frame, references, scopes, book["offers"], partial=args.partial)
    args.output.mkdir(mode=0o700, parents=True, exist_ok=True)
    skip_hosts = {site_host(case["url"]) for path in args.prior_draw for case in load(path)["cases"]}
    skip_hosts.discard("")
    skip_groups = {c["group"] for cases in pools.values() for c in cases if site_host(c["url"]) in skip_hosts}
    random_draw = grouped_sample(pools[frames[0]], args.random_count, args.seed, skip_hosts, skip_groups, 2)
    if len(random_draw) != args.random_count:
        raise ValueError(f"Only {len(random_draw)} eligible cases for the random draw")
    if args.restored_frame:
        skip_groups |= {c["group"] for c in random_draw}
        restored_pool = [c for c in pools[frames[1]] if c["restore"]]
        restored_draw = grouped_sample(restored_pool, args.restored_count, args.seed + 1,
                                       skip_hosts, skip_groups, 1)
    else:
        restored_pool, restored_draw = [], []
    for name, frame, sample in (("random", frames[0], random_draw), ("restored", frames[-1], restored_draw)):
        if name == "restored" and not args.restored_frame:
            continue
        private = {"frame": str(frame.resolve()), "cases": sample}
        _publish(args.output / f"{name}.json", (json.dumps(private, ensure_ascii=False) + "\n").encode())
    summary = {
        "detector": receipt(),
        "audit_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "seed": args.seed,
        "partial": args.partial,
        "reference_rows": reference_rows,
        "inputs": {str(path): hashlib.sha256(path.read_bytes()).hexdigest()
                   for path in (args.spam_references, args.source_scopes, args.book_offers, *args.prior_draw)},
        "frames": {str(frame): {
            "pool": len(cases),
            "restored": dict(Counter(c["restore"] for c in cases if c["restore"])),
            "peer_pages": len({c["row"] for c in cases if c["row"] in peers}),
            "copy_kinds_by_page": dict(Counter(dict((c["row"], c["copy"]["kind"]) for c in cases).values())),
        } for frame, cases in pools.items()},
        "sample_sizes": {"random": len(random_draw), "restored": len(restored_draw)},
        "restored_pool_size": len(restored_pool),
    }
    _publish(args.output / "receipt.json", (json.dumps(summary, indent=2) + "\n").encode())
    _publish(args.output / "copy-peers.json", (json.dumps(peers, ensure_ascii=False) + "\n").encode())
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
