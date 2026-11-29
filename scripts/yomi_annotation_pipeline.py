"""Annotate privacy-cleared sentences and propose dictionary additions."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path

import yomi_alphabet_intake as alphabet
import yomi_boundary_correction as correction
import yomi_boundary_pilot as boundary
import yomi_content_intake as content
import yomi_dictionary_candidates as dictionary_candidates
import yomi_privacy_intake as privacy
import yomi_reading_pilot as reading
import yomi_reading_review as review
import yomi_rendaku_review as rendaku
from yomi_api_cache import APIQueryCache
from yomi_lexicon import annotation_dictionary
from yomi_segmentation import prepare_annotation, sudachi_b


def write_receipt(directory, name, value):
    with (directory / f"{name}.json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)
        stream.write("\n")


def annotate_skips(reviewed, documents):
    """Prepare restorable annotations without changing the existing skip decisions."""
    skipped = [row for row in reviewed["rows"] if row["status"] in {"skip_alphabet", "skip_source", "skip_masking"}]
    if not skipped:
        return dict(drafts={"rows": []}, reviewed={"rows": []})
    tokenize = sudachi_b(reviewed=True)
    items = []
    for row in skipped:
        prepared = prepare_annotation(row["text"], tokenize)
        items.append((row["number"], prepared, *boundary.boundary_view(prepared)))
    with ThreadPoolExecutor(max_workers=6) as pool:
        screening = boundary.grammar_then_boundary(items, rendaku.SOL, 10, pool, APIQueryCache(),
                                                   continue_after_source_skip=True)
    # Preserve source verdicts in the receipt and keep going in the restored draft.
    routing = dict(rows=[{**row, "answer": {**row["answer"], "grammar": "OK"}} for row in screening["rows"]])
    intake = {"rows": [dict(number=row["number"], text=row["text"], skip=False) for row in skipped]}
    repairs = correction.run(routing, intake)
    rows = reading.prepare_rows(routing, repairs, intake, annotation_dictionary().create(), retain_source_skips=True)
    drafts = reading.assign_prepared_rows(rows, retain_masked=True)
    voiced = rendaku.run(drafts)
    numbers = {row["number"] for row in skipped}
    context_only = [dict(number=row["number"], text=row["text"], status="context") for row in reviewed["rows"]
                    if row["number"] not in numbers and row["status"] not in review.PRIVATE_STATUSES and "text" in row]
    final = review.run({**drafts, "rows": [*drafts["rows"], *context_only]}, voiced, documents, allow_web_search=False)
    final["rows"] = [row for row in final["rows"] if row["number"] in numbers]
    return dict(screening=screening, correction=repairs, drafts=drafts, rendaku=voiced, reviewed=final)


def attach_skip_annotations(reviewed, restore):
    drafts, final = reading.indexed(restore["drafts"]), reading.indexed(restore["reviewed"])
    for row in reviewed["rows"]:
        number = row["number"]
        if number in final:
            row["restorable"] = dict(draft=drafts[number], row=final[number])


def run(source, documents, directory, *, screen_privacy=False):
    if directory.exists():
        raise FileExistsError(directory)
    privacy_receipt = None
    if screen_privacy:
        source, documents, privacy_receipt = privacy.run(source, documents)
    source_rows = reading.indexed(source)
    eligible = [row for row in source_rows.values() if row["status"] == "ready_for_reading"]
    if any(row["status"] != "ready_for_reading"
           and (row["status"] not in review.PRIVATE_STATUSES or "text" in row)
           for row in source_rows.values()):
        raise ValueError("Expected privacy statuses and text only on cleared rows")
    context = review.document_index(documents, source_rows)
    if context.keys() - source_rows.keys() or any(
        row["number"] not in context or not row["text"].strip() for row in eligible
    ):
        raise ValueError("Every cleared sentence must have nonblank text and a document occurrence")
    source, documents, content_receipt = content.run(source, documents)
    source_rows = reading.indexed(source)
    eligible = [row for row in source_rows.values() if row["status"] == "ready_for_reading"]
    directory.mkdir(mode=0o700, parents=True, exist_ok=False)

    def record(name, value):
        write_receipt(directory, name, value)
        print(name, flush=True)
        return value

    if privacy_receipt is not None:
        record("00-privacy", privacy_receipt)
    record("00-content", content_receipt)
    intake = alphabet.screen([row["text"] for row in eligible])
    for row, original in zip(intake["rows"], eligible, strict=True):
        row["number"] = original["number"]
    record("01-alphabet", intake)
    passed = [row for row in intake["rows"] if not row["skip"]]
    screening = boundary.run([row["text"] for row in passed], rendaku.SOL, "en", 10, 6,
                             labels_only=True, grammar=True)
    for row in screening["rows"]:
        row["number"] = passed[row["number"] - 1]["number"]
    for key in ("grammar_batches", "source_confirmation_batches", "batches"):
        for batch in screening[key]:
            batch["numbers"] = [passed[number - 1]["number"] for number in batch["numbers"]]
    record("02-screening", screening)
    repairs = record("03-correction", correction.run(screening, intake))
    drafts = reading.run(screening, repairs, intake)
    drafts_by_number = reading.indexed(drafts)
    alphabet_skips = {row["number"] for row in intake["rows"] if row["skip"]}
    drafts["rows"] = []
    for number, row in source_rows.items():
        if number in alphabet_skips:
            row = {**row, "status": "skip_alphabet"}
        drafts["rows"].append(drafts_by_number.get(number, row))
    record("04-reading", drafts)
    voiced = record("05-rendaku", rendaku.run(drafts))
    reviewed = review.run(drafts, voiced, documents)
    restore = annotate_skips(reviewed, documents)
    attach_skip_annotations(reviewed, restore)
    record("06-reading-review", reviewed)
    candidates = record("07-dictionary-candidates", dictionary_candidates.run(drafts, reviewed, repairs, documents))
    record("08-skip-restore", restore)
    return dict(rows=Counter(row["status"] for row in reviewed["rows"]),
                candidates=Counter(row["status"] for row in candidates["candidates"].values()))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sentences", type=Path, help="JSON rows with stable sentence IDs and privacy status")
    parser.add_argument("documents", type=Path, help="JSON document manifest with source offsets")
    parser.add_argument("directory", type=Path, help="New local receipt directory")
    parser.add_argument("--screen-privacy", action="store_true",
                        help="Screen new selected sentences with their full source documents")
    args = parser.parse_args()
    print(run(json.loads(args.sentences.read_bytes()), json.loads(args.documents.read_bytes()),
              args.directory, screen_privacy=args.screen_privacy))


if __name__ == "__main__":
    main()
