"""Replay completed, non-skipped sentences with the local analyzer and no API calls."""
import argparse
from collections import Counter
from functools import lru_cache
import json
from pathlib import Path

from sudachipy import SplitMode

from bccwj_ruby import dictionary_readings
from build_yomi_pages import local_reading_row, prepared_readings
from yomi_lexicon import annotation_dictionary
from yomi_reading_pilot import sudachi_baseline_metadata
from yomi_segmentation import prepare_annotation


def analyze(text, tokenizer, lookup, *, tuned=True):
    tokens = tokenizer.tokenize(text, SplitMode.B)
    prepared = prepare_annotation(text, lambda _: tokens, tuned=tuned)
    prepared["sudachi_meta"] = sudachi_baseline_metadata(text, tokens, tokenizer)
    baseline = prepared_readings(prepared, lookup, tuned=tuned)
    row, _ = local_reading_row(text, prepared, baseline)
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
    parser.add_argument("--through-document", type=int, help="Last display number, inclusive")
    parser.add_argument("--export", type=Path, help="New private training JSONL, implies --untuned")
    parser.add_argument("--untuned", action="store_true", help="Disable local tuning to avoid training on its own output")
    parser.add_argument("--compare", action="store_true", help="Also score the baseline and count gains and losses")
    parser.add_argument("--model-directory", type=Path, help="Evaluate a trial set of the three tuning tables")
    args = parser.parse_args()
    if (args.export or args.untuned) and (args.compare or args.model_directory):
        parser.error("--export and --untuned cannot evaluate a tuned model")
    if args.model_directory:
        # The CLI starts with empty model caches. Never install trial weights in the working lexicon.
        import yomi_learned_boundaries as boundaries
        import yomi_reading_classifier as classifier
        import yomi_reading_rules as rules
        boundaries.MODEL = args.model_directory / boundaries.MODEL.name
        classifier.SOURCE = args.model_directory / classifier.SOURCE.name
        rules.SOURCE = args.model_directory / rules.SOURCE.name
        boundaries.rules()
        classifier.model()
        rules.rules()
    if args.export:
        args.export.touch(mode=0o600, exist_ok=False)
        with args.export.open("w", encoding="utf-8") as stream:
            replay(args, stream)
    else:
        replay(args)


def replay(args, stream=None):
    dictionary = annotation_dictionary()
    tokenizer = dictionary.create(SplitMode.B)
    lookup = lru_cache(maxsize=50000)(lambda word: dictionary_readings(word, dictionary))
    totals = Counter()
    for entry in json.loads((args.bundle / "index.json").read_bytes())["documents"]:
        if (entry["state"] != "completed" or entry.get("skipped")
                or entry["display_number"] < args.from_document
                or (args.through_document and entry["display_number"] > args.through_document)):
            continue
        path = args.bundle / "documents" / f"{entry['number']}.json"
        doc = json.loads(path.read_bytes())
        if doc["revision"] != entry["revision"]:
            raise ValueError(f"Document changed during benchmark: {path}")
        totals["documents"] += 1
        for row in doc["sentences"]:
            if row["status"] != "draft" or not row.get("units"):
                continue
            text = row["text"]
            local = analyze(text, tokenizer, lookup, tuned=not (args.export or args.untuned))
            current = score(local, row["units"])
            totals.update(current)
            if args.compare:
                original = score(analyze(text, tokenizer, lookup, tuned=False), row["units"])
                totals.update({"baseline_" + key: value for key, value in original.items()})
                totals["gained"] += current["exact_match"] > original["exact_match"]
                totals["lost"] += current["exact_match"] < original["exact_match"]
            if stream is not None:
                data = [entry["display_number"], row["number"],
                        [[text[a:b], k] for (a, b), k in sorted(local.items())],
                        [[u["surface"], u["reading"], int(u["target"])] for u in row["units"]]]
                print(json.dumps(data, ensure_ascii=False), file=stream)
    print(json.dumps(totals, indent=2))


if __name__ == "__main__":
    main()
