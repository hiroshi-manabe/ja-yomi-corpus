"""Select Japanese sentences from a bounded local batch using structural quality, spam and fluency checks."""
import argparse
from collections import Counter, defaultdict
from contextlib import nullcontext
import hashlib
import json
from pathlib import Path
import sys


def checked_documents(documents):
    from source_snapshot import POPULATION
    rows, ids, used = [], set(), set()
    for position, item in enumerate(documents, start=1):
        if (not isinstance(item, dict) or not isinstance(item.get("id"), str) or not item["id"]
                or not isinstance(item.get("text"), str) or not isinstance(item.get("url", ""), str)):
            raise ValueError(f"Document {position} needs a unique string id, string text and optional string url")
        if "fineweb2_row" in item:
            row = item["fineweb2_row"]
            if type(row) is not int or not 0 <= row < POPULATION:
                raise ValueError(f"Invalid original FineWeb2 row in document {position}")
        else:
            # Local identifiers occupy a disjoint range. Hash ranks survive input reordering.
            key = hashlib.sha256(b"ja-yomi-local-id\0" + item["id"].encode()).digest()[:8]
            row = int.from_bytes(key, "big") | (1 << 63)
        if item["id"] in ids or row in used:
            raise ValueError(f"Repeated document ID or row identity at document {position}")
        ids.add(item["id"])
        used.add(row)
        rows.append((row, {"id": item["id"], "text": item["text"], "url": item.get("url", "")}))
    return rows


def select_documents(documents, models, *, campaign_references=None):
    """Return kept {id,start,end,text} occurrences and aggregate selection-stage counts."""
    import assemble_selection as assemble
    import quality_policy

    rows = checked_documents(documents)
    counts = Counter({stage: 0 for stage in quality_policy.STAGES})
    counts.update(fragments=0, identical_surface_cap=0)
    candidates, surfaces = [], defaultdict(list)
    if rows:
        selector = quality_policy.load_quality_selector(models, campaign_references=campaign_references)
        for row, record in rows:
            for entry in selector.candidates(record, row, counts=counts):
                coord = (entry.row, entry.start, entry.end)
                surfaces[entry.digest].append(coord)
                candidates.append((coord, record))

    accepted = set()
    for coords in surfaces.values():
        if len(coords) > 3:
            accepted.update(assemble._select_contexts(coords, set(), 3, assemble.SEED))
        else:
            accepted.update(coords)
    counts["identical_surface_cap"] = len(candidates) - len(accepted)
    selected = [{"id": record["id"], "start": coord[1], "end": coord[2], "text": record["text"][coord[1]:coord[2]]}
                for coord, record in candidates if coord in accepted]
    omitted = {k: v for k, v in counts.items() if k != "fragments"}
    if sum(omitted.values()) + len(selected) != counts["fragments"]:
        raise ValueError("Stage counts do not reconcile to the original source fragments")
    summary = {"quality_policy_sha256": quality_policy.policy_sha256(),
               "documents": len(rows), "documents_without_url": sum(not r["url"] for _, r in rows),
               "fragments": counts["fragments"], "selected": len(selected), "omitted_by_stage": omitted}
    return selected, summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", help="UTF-8 JSONL file, or - for stdin")
    parser.add_argument("--models", type=Path, required=True, help="Directory containing the installed Ruri and Rinna models")
    parser.add_argument("--summary", type=Path, help="Write aggregate counts as a JSON file (default: stderr)")
    args = parser.parse_args()
    if args.summary is not None and args.input != "-" and args.summary.resolve() == Path(args.input).resolve():
        parser.error("The input and summary paths must be different")
    with (open(args.input, encoding="utf-8") if args.input != "-" else nullcontext(sys.stdin)) as stream:
        docs = []
        for number, line in enumerate(stream, 1):
            if line.strip():
                try:
                    docs.append(json.loads(line))
                except json.JSONDecodeError:
                    parser.error(f"Invalid JSON on line {number}")
    try:
        kept, summary = select_documents(docs, args.models)
    except (ValueError, FileNotFoundError) as exc:
        parser.exit(1, f"{exc}\n")
    for item in kept:
        print(json.dumps(item, ensure_ascii=False))
    counts_json = json.dumps(summary, sort_keys=True)
    if args.summary is None:
        print(counts_json, file=sys.stderr)
    else:
        args.summary.write_text(counts_json + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
