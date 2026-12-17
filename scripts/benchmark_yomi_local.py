"""Replay completed, non-skipped sentences with the local analyzer and no API calls."""
import argparse
from collections import Counter
from functools import lru_cache
import json
from pathlib import Path

from sudachipy import SplitMode

from bccwj_ruby import dictionary_readings
from build_yomi_pages import prepared_readings
from yomi_lexicon import annotation_dictionary
from yomi_reading_pilot import reading_view, sudachi_baseline_metadata
from yomi_reading_review import finalize_numeric_units
from yomi_segmentation import prepare_annotation


def analyze(text, tokenizer, lookup):
    tokens = tokenizer.tokenize(text, SplitMode.B)
    prepared = prepare_annotation(text, lambda _: tokens)
    prepared["sudachi_meta"] = sudachi_baseline_metadata(text, tokens, tokenizer)
    baseline = prepared_readings(prepared, lookup)
    _, units = reading_view(prepared, prepared["units"])
    for unit in units:
        if "number" in unit:
            unit["reading"] = (unit.get("fixed_reading") or unit["reading"]
                               or baseline.get(tuple(unit["span"])))
    row = dict(text=text, number=0, units=units)
    finalize_numeric_units(row)
    return {tuple(u["span"]): u["reading"] for u in row["units"]}


def score(local, reviewed):
    gold = {(u["start"], u["end"]): u["reading"] for u in reviewed}
    targets = {(u["start"], u["end"]) for u in reviewed if u["target"]}
    aligned = targets.intersection(local)

    def combined(spans):
        return "".join(spans[key] or "" for key in sorted(spans))

    return Counter(sentences=1, boundaries_match=int(local.keys() == gold.keys()),
                   combined_reading_match=int(combined(local) == combined(gold)),
                   exact_match=int(local == gold), targets=len(targets), aligned=len(aligned),
                   correct=sum(local[k] == gold[k] for k in aligned),
                   missing=sum(not local[k] and bool(gold[k]) for k in aligned))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path, help="Pages docs directory")
    parser.add_argument("--from-document", type=int, default=1, help="First display number, inclusive")
    args = parser.parse_args()
    dictionary = annotation_dictionary()
    tokenizer = dictionary.create(SplitMode.B)
    lookup = lru_cache(maxsize=50000)(lambda word: dictionary_readings(word, dictionary))
    totals = Counter()
    for entry in json.loads((args.bundle / "index.json").read_bytes())["documents"]:
        if entry["state"] != "completed" or entry["display_number"] < args.from_document:
            continue
        path = args.bundle / "documents" / f"{entry['number']}.json"
        doc = json.loads(path.read_bytes())
        if doc["revision"] != entry["revision"]:
            raise ValueError(f"Document changed during benchmark: {path}")
        totals["documents"] += 1
        for row in doc["sentences"]:
            if doc.get("skipped") or row["status"].startswith(("skip", "excl")) or not row.get("units"):
                continue
            totals.update(score(analyze(row["text"], tokenizer, lookup), row["units"]))
    print(json.dumps(totals, indent=2))


if __name__ == "__main__":
    main()
