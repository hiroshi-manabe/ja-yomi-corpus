"""Draw rejected FineWeb2 sentences and group related sources before review."""

import argparse
from collections import Counter, defaultdict
import hashlib
import json
import os
from pathlib import Path
import random
from urllib.parse import urlsplit

from draw_spam_sentence_audit import load, source_pages
from spam_audit_patterns import AuditPatterns
from spam_source_evidence import SourceEvidence


def rejection_population(frame, patterns, sources):
    outcomes = load(frame / "outcomes.json")
    changes = load(frame / "structural-changes.json")["affected"]
    for page in source_pages(sorted(frame.glob("scan-*.json.gz"))):
        entries = page.get("entries", ())
        if not entries:
            continue
        row = page["row"]
        record = page["record"]
        text, url = record["text"], record["url"]
        structurally_kept = {tuple(span) for span in outcomes[str(row)].get("entries", ())}
        removed = changes.get(str(row), {}).get("removed", {})
        overlays = patterns.overlays(text, url)
        source_lane = sources.lane(record)
        for start, end in entries:
            reasons = []
            if (start, end) not in structurally_kept:
                reasons += [key for key, spans in removed.items() if [start, end] in spans]
                if not reasons:
                    reasons.append("paired_promotional_copy")
            reasons += [key for key, spans in overlays.items() if any(start < hi and lo < end for lo, hi in spans)]
            if not source_lane:
                reasons.append("source_evidence_required")
            if reasons:
                yield (row, start, end, reasons, record)


class RelatedSources:
    def __init__(self):
        self.parents = {}

    def root(self, item):
        path = []
        while item in self.parents:
            path.append(item)
            item = self.parents[item]
        for node in path:
            self.parents[node] = item
        return item

    def join(self, a, b):
        a, b = sorted((self.root(a), self.root(b)))
        if a != b:
            self.parents[b] = a


def site_host(url):
    try:
        return (urlsplit(url).hostname or "").rstrip(".").removeprefix("www.")
    except ValueError:
        return ""


def draw(frame, count, seed, reference, source_scopes, *, exclude_hosts=(), max_per_group=None):
    if count < 1 or max_per_group is not None and max_per_group < 1:
        raise ValueError("Sample size and group cap must be positive")
    frozen = load(frame / "frozen.json")
    if load(frame / "receipt.json")["frozen"] != frozen:
        raise ValueError("Scan receipt and frozen configuration disagree")
    patterns = AuditPatterns(load(reference), frozen["revision"])
    sources = SourceEvidence(load(source_scopes), frozen["revision"])
    pool = list(rejection_population(frame, patterns, sources))
    restricted = bool(exclude_hosts) or max_per_group is not None
    picked = random.Random(seed).sample(pool, len(pool) if restricted else count)
    pairs = load(frame / "discovery-pairs.json")
    related = RelatedSources()
    witnesses = defaultdict(list)
    for pair in pairs:
        a, b = pair["a"]["row"], pair["b"]["row"]
        related.join(f"page:{a}", f"page:{b}")
        if restricted:
            for side in ("a", "b"):
                endpoint = pair[side]
                host = endpoint["host"].lower().rstrip(".").removeprefix("www.")
                if host:
                    related.join(f"page:{endpoint['row']}", f"host:{host}")
        for left, right, text_a, text_b, _ in pair["witnesses"]:
            witnesses[a].append((left, left + len(text_a), text_b))
            witnesses[b].append((right, right + len(text_b), text_a))
    for row, _, _, _, record in picked:
        if host := site_host(record["url"]):
            related.join(f"page:{row}", f"host:{host}")
    if restricted:
        excluded = {related.root(f"host:{host}") for host in exclude_hosts if host}
        group_sizes = Counter()
        selected = []
        for item in picked:
            group = related.root(f"page:{item[0]}")
            if group in excluded or max_per_group is not None and group_sizes[group] >= max_per_group:
                continue
            group_sizes[group] += 1
            selected.append(item)
            if len(selected) == count:
                break
        if len(selected) != count:
            raise ValueError(f"Only {len(selected)} sentences satisfy the requested source restrictions")
        picked = selected
    cases = []
    groups = defaultdict(list)
    for i, (row, start, end, reasons, record) in enumerate(picked, 1):
        text = record["text"]
        group = related.root(f"page:{row}")
        peers = [value for lo, hi, value in witnesses[row] if start < hi and lo < end]
        cases.append({
            "index": i, "row": row, "start": start, "end": end, "reasons": reasons, "group": group,
            "url": record["url"], "dump": record["dump"], "text": text[start:end],
            "before": text[max(0, start - 180):start], "after": text[end:end + 180],
            "counterpart": max(peers, key=len, default=""),
        })
        groups[group].append(i)
    order = sorted(groups)
    random.Random(f"{seed}:group-split").shuffle(order)
    total = 0
    heldout = set()
    for group in order:
        if total >= round(count * 0.3):
            break
        heldout.add(group)
        total += len(groups[group])
    for case in cases:
        case["split"] = "heldout" if case["group"] in heldout else "development"
    return {
        "frame": str(frame.resolve()), "revision": frozen["revision"], "seed": seed, "pool": len(pool),
        "reference_sha256": hashlib.sha256(reference.read_bytes()).hexdigest(),
        "source_scopes_sha256": hashlib.sha256(source_scopes.read_bytes()).hexdigest(),
        "outcomes_sha256": hashlib.sha256((frame / "outcomes.json").read_bytes()).hexdigest(),
        "cases": cases,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("frame", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--reference", type=Path, required=True)
    parser.add_argument("--source-scopes", type=Path, required=True)
    parser.add_argument("--count", type=int, default=5000)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--exclude-sources-from", action="append", default=[], type=Path,
                        help="Keep hosts in a previous draw, and their identified peers, out of this draw")
    parser.add_argument("--max-per-group", type=int, help="Maximum sampled occurrences per connected group")
    args = parser.parse_args()
    prior = [(path, path.read_bytes()) for path in args.exclude_sources_from]
    hosts = {site_host(case["url"]) for _, raw in prior for case in json.loads(raw)["cases"]}
    review = draw(args.frame, args.count, args.seed, args.reference, args.source_scopes,
                  exclude_hosts=hosts, max_per_group=args.max_per_group)
    if prior or args.max_per_group is not None:
        review["source_restrictions"] = {
            "prior_sha256": [hashlib.sha256(raw).hexdigest() for _, raw in prior],
            "normalized_hosts_excluded": len(hosts - {""}),
            "max_per_group": args.max_per_group,
        }
    with open(args.output, "x", encoding="utf-8", opener=private_file) as stream:
        json.dump(review, stream, ensure_ascii=False)
        stream.write("\n")
    print(review["pool"], Counter(case["split"] for case in review["cases"]), flush=True)


def private_file(path, flags):
    return os.open(path, flags, mode=0o600)


if __name__ == "__main__":
    main()
