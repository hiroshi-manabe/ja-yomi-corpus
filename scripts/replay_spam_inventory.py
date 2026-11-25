"""Replay the experimental spam gate on the pinned, reviewed pattern inventory."""

import argparse
from bisect import bisect_right
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import gzip
import hashlib
import json
from pathlib import Path

import regional_rewrite
import source_snapshot
from selection_manifest import _publish
import spam_coverage_gate as gate
import spam_structural_patterns as structural
from word_salad_filter import text_reason

INVENTORY = Path(__file__).resolve().parent.parent / "docs" / "spam-pattern-inventory.json"
CONTROLS = (
    7561068, 106846845, 106846846, 288254150, 385674534, 19566275, 19566276,
    138493556, 103814561, 143026643, 398371904, 203611880,
)


def load(path):
    return json.loads(path.read_bytes())


def local_records(root, wanted):
    records = {}
    for path in sorted((root / "spam-families-cached").glob("witness-pages*.json")):
        records.update((int(row), record) for row, record in load(path).items() if int(row) in wanted)
    catalog = source_snapshot.shards()
    starts = [shard.first_row for shard in catalog]
    unresolved = wanted - records.keys()
    shard_numbers = {bisect_right(starts, row) - 1 for row in unresolved}
    for path in sorted((root / "spam-coverage").glob("heldout-round-*/scan-*.json.gz")):
        if int(path.name.split("-")[1]) not in shard_numbers:
            continue
        with gzip.open(path, "rt", encoding="utf-8") as f:
            for item in json.load(f)["pages"]:
                if item["row"] in wanted and "record" in item:
                    records[item["row"]] = item["record"]
    for row, item in records.items():
        if not item["text"] or not item["url"]:
            raise ValueError(f"Missing source text or URL for row {row}")
    return records


def candidate_pairs(root, records):
    paths = set(root.glob("spam-families-*/pairs.json"))
    paths.update(root.glob("spam-coverage/*/discovery-pairs.json"))
    paths.update(root.glob("spam-coverage/*/pairs.json"))
    for path in sorted(paths):
        for pair in load(path):
            known = [(index, records[pair[key]["row"]]["text"])
                     for index, key in enumerate(("a", "b")) if pair[key]["row"] in records]
            if not known:
                continue
            witnesses = [w for w in pair["witnesses"]
                         if all(text.startswith(w[2 + side], w[side]) for side, text in known)]
            if witnesses:
                yield dict(pair, witnesses=witnesses)


def get_rows(rows):
    return list(source_snapshot.selected_rows(rows, columns=("text", "url", "dump")))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("benchmark", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--fetch-missing", action="store_true", help="Use sparse reads from the pinned source")
    parser.add_argument("--structural", action="store_true", help="Also replay additional structural evidence")
    parser.add_argument("--specialists", action="store_true", help="Score each type against its own specialist")
    args = parser.parse_args()
    args.output.mkdir(mode=0o700, parents=True, exist_ok=True)
    inventory = load(INVENTORY)
    patterns = [row for family in inventory["families"] for row in family["patterns"]]
    if inventory["revision"] != source_snapshot.REVISION or len({p["id"] for p in patterns}) != len(patterns):
        raise ValueError("Unexpected revision or duplicate pattern identifiers")
    wanted = {*CONTROLS, *(row for p in patterns for row in p["rows"])}
    records = local_records(args.benchmark, wanted)
    cache = args.output / "source-rows.json"
    cached = {}
    if cache.exists():
        stored = load(cache)
        if stored["revision"] != source_snapshot.REVISION:
            raise ValueError("The cache is from a different FineWeb2 revision")
        cached = {int(row): value for row, value in stored["pages"].items()}
        records.update((row, value) for row, value in cached.items() if row in wanted)
    missing = sorted(wanted - records.keys())
    if missing and args.fetch_missing:
        batches = [missing[i::6] for i in range(min(6, len(missing)))]
        with ThreadPoolExecutor(max_workers=len(batches)) as pool:
            fetched = dict(item for batch in pool.map(get_rows, batches) for item in batch)
        records.update(fetched)
        cache_data = {"revision": source_snapshot.REVISION, "pages": cached | fetched}
        _publish(cache, json.dumps(cache_data, ensure_ascii=False).encode())
    if missing := sorted(wanted - records.keys()):
        parser.error(f"Source rows unavailable: {missing}. Use --fetch-missing to retrieve them.")

    pairs = list(candidate_pairs(args.benchmark, records))
    overlays = gate.pair_overlays(pairs, {row: len(record["text"]) for row, record in records.items()})
    extras = structural.structural_overlays(records, pairs) if args.structural else {}
    checks = {}
    for row, record in sorted(records.items()):
        text = record["text"]
        spans = sorted(overlays.get(row, ()))
        checks[row] = {"baseline": text_reason(text), "document": gate.document_reason(text, record["url"]),
                       "paired_spans": spans, "text_sha256": hashlib.sha256(text.encode()).hexdigest()}
    for row, by_reason in extras.items():
        checks[row]["structural"] = {reason: sorted(spans) for reason, spans in sorted(by_reason.items())}

    def signal(row):
        check = checks[row]
        return bool(check["document"] or check["paired_spans"] or check.get("structural"))

    statuses = {}
    for p in patterns:
        signals = sum(signal(i) for i in p["rows"])
        statuses[p["id"]] = "all" if signals == len(p["rows"]) else "some" if signals else "none"

    receipt = {"revision": source_snapshot.REVISION, "gate": gate.VERSION,
               "gate_sha256": hashlib.sha256(Path(gate.__file__).read_bytes()).hexdigest(),
               "inventory_sha256": hashlib.sha256(INVENTORY.read_bytes()).hexdigest(),
               "counts": Counter(statuses.values()), "patterns": statuses, "controls": list(CONTROLS), "rows": checks}
    if args.structural:
        receipt["foreign_query_review_leads"] = {
            row: result for row, record in records.items()
            if (result := structural.inline_foreign_query_leads(record["text"]))
        }
        receipt["structural"] = {"version": structural.VERSION,
                                 "sha256": hashlib.sha256(Path(structural.__file__).read_bytes()).hexdigest(),
                                 "regional_sha256": hashlib.sha256(Path(regional_rewrite.__file__).read_bytes()).hexdigest()}
    specialist_summary = {}
    if args.specialists:
        import spam_specialists as specialists

        evidence = specialists.specialist_overlays(records, pairs, include_review=True)
        specialist_checks = {}
        for pattern in patterns:
            key = pattern["id"]
            hits = [row for row in pattern["rows"] if key in evidence.get(row, {})]
            specialist_checks[key] = {
                "hit_rows": hits, "missed_rows": sorted(set(pattern["rows"]) - set(hits)),
                "review_only": key in specialists.REVIEW_ONLY,
            }
        exact = sum(not detail["missed_rows"] for detail in specialist_checks.values())
        signaled = sum(bool(detail["hit_rows"]) for detail in specialist_checks.values())
        controls = {row: sorted(evidence.get(row, {})) for row in CONTROLS}
        specialist_summary = {
            "specialists_all_witnesses": exact, "specialists_any_witness": signaled,
            "specialists_controls_with_signal": sum(bool(value) for value in controls.values()),
        }
        receipt["specialists"] = {
            **specialists.receipt(), "checks": specialist_checks, "controls": controls,
        }
    _publish(args.output / "receipt.json", (json.dumps(receipt, indent=2) + "\n").encode())
    print(json.dumps({"families": len(inventory["families"]), "patterns": len(patterns),
                      "witness_rows": len(wanted - set(CONTROLS)), "counts": receipt["counts"],
                      "controls_with_signal": sum(signal(r) for r in CONTROLS), **specialist_summary}))


if __name__ == "__main__":
    main()
