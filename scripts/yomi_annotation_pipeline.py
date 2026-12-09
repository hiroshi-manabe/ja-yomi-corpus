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
import yomi_kana_boundary as kana_boundary
import yomi_katakana_boundary as katakana_boundary
import yomi_privacy_intake as privacy
import yomi_reading_pilot as reading
import yomi_reading_review as review
import yomi_repeated_expressions as repeated
import yomi_rendaku_review as rendaku
from bccwj_ruby import width_key
from html_entities import FILTERED_HTML_ENTITY, has_html_entity
from yomi_api_cache import APIQueryCache
from yomi_lexicon import annotation_dictionary
from yomi_segmentation import checked_units, prepare_annotation, sudachi_b
from yomi_source_skips import KANGXI_RADICAL, KANGXI_SKIP_KIND, KANGXI_SKIP_NOTE


def write_receipt(directory, name, value):
    with (directory / f"{name}.json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)
        stream.write("\n")


def annotate_skips(reviewed, documents, *, saved_screening=None, saved_repairs=None):
    """Prepare restorable annotations without changing the existing skip decisions."""
    skipped = [row for row in reviewed["rows"]
               if row["status"] in {"skip_alphabet", "skip_source", "skip_masking"}
               and (row.get("reason") or {}).get("kind") != KANGXI_SKIP_KIND]
    if not skipped:
        return dict(drafts={"rows": []}, reviewed={"rows": []})
    numbers = {row["number"] for row in skipped}
    reusable_repairs = [row for row in (saved_repairs or {}).get("rows", ())
                        if row["number"] in numbers and row.get("source_space_joins")]
    reusable_numbers = {row["number"] for row in reusable_repairs}
    reusable_screening = [row for row in (saved_screening or {}).get("rows", ())
                          if row["number"] in reusable_numbers]
    tokenize = sudachi_b(reviewed=True)
    items = []
    for row in skipped:
        if row["number"] in reusable_numbers:
            continue
        prepared = prepare_annotation(row["text"], tokenize)
        items.append((row["number"], prepared, *boundary.boundary_view(prepared)))
    screening = {"rows": []}
    if items:
        with ThreadPoolExecutor(max_workers=6) as pool:
            screening = boundary.grammar_then_boundary(items, rendaku.SOL, 10, pool, APIQueryCache(),
                                                       continue_after_source_skip=True)
    # Preserve source verdicts in the receipt and keep going in the restored draft.
    routing = dict(rows=[{**row, "answer": {**row["answer"], "grammar": "OK"}} for row in screening["rows"]])
    intake = {"rows": [dict(number=row["number"], text=row["text"], skip=False) for row in skipped]}
    repairs = correction.run(routing, intake) if items else {"rows": [], "calls": []}
    screening["rows"].extend(reusable_screening)
    routing["rows"].extend(reusable_screening)
    repairs["rows"].extend(reusable_repairs)
    rows = reading.prepare_rows(routing, repairs, intake, annotation_dictionary().create(),
                                retain_source_skips=True, read_tentative=True)
    drafts = reading.assign_prepared_rows(rows, retain_masked=True)
    overrides = rendaku.load_overrides()
    voiced = rendaku.run(drafts, overrides=overrides)
    context_only = [dict(number=row["number"], text=row["text"], status="context") for row in reviewed["rows"]
                    if row["number"] not in numbers and row["status"] not in review.PRIVATE_STATUSES and "text" in row]
    final = review.run({**drafts, "rows": [*drafts["rows"], *context_only]}, voiced, documents,
                       allow_web_search=False, overrides=overrides)
    final["rows"] = [row for row in final["rows"] if row["number"] in numbers]
    joins = dictionary_candidates.run(drafts, final, repairs, documents, joins_only=True)
    apply_dictionary_join_decisions(final, joins)
    return dict(screening=screening, correction=repairs, drafts=drafts, rendaku=voiced, reviewed=final,
                dictionary_joins=joins)


def attach_skip_annotations(reviewed, restore):
    drafts, final = reading.indexed(restore["drafts"]), reading.indexed(restore["reviewed"])
    for row in reviewed["rows"]:
        number = row["number"]
        if number in final:
            row["restorable"] = dict(draft=drafts[number], row=final[number])



def apply_dictionary_join_decisions(reviewed, report):
    """Restore only the original parts of explicitly rejected joins."""
    rows = reading.indexed(reviewed)
    splits = {}
    for candidate in report["candidates"].values():
        status = candidate["status"]
        if status not in {"restore_split", "review_join"}:
            continue
        for evidence in candidate["evidence"]:
            if not evidence.get("original_parts"):
                continue
            number = evidence["number"]
            span = tuple(evidence["span"])
            unit, = (u for u in rows[number]["units"] if tuple(u["span"]) == span)
            if status == "review_join":
                unit.setdefault("review", []).append("alphanumeric_join_review")
            else:
                splits.setdefault(number, {})[span] = evidence["original_parts"]

    pending = []
    for number, replacements in splits.items():
        row = rows[number]
        parts = [part for group in replacements.values() for part in group]
        spans = {(a, b) for a, b, _ in parts}
        defaults = {(a, b): kana for a, b, part in parts
                    if (kana := reading.LATIN_LETTER_READINGS.get(width_key(part).upper()))}
        proposed = [part for unit in row["units"] for part in
                    replacements.get(tuple(unit["span"]), [(*unit["span"], unit["surface"])])]
        units = checked_units(row["text"], proposed)
        faces = [unit["span"] for unit in row["units"] if unit["method"] == "kaomoji"]
        view, records = reading.reading_view(dict(text=row["text"], kaomoji_spans=faces, kanji_digit_runs=[]),
                                              units, target_spans=spans - defaults.keys())
        pending.append(dict(number=number, status="draft", api_view=view,
                            units=[unit for unit in records if unit["span"] in spans], defaults=defaults))

    targeted = [row for row in pending if any("number" in unit for unit in row["units"])]
    calls = []
    if targeted:
        cache = APIQueryCache()
        for start in range(0, len(targeted), 10):
            calls.extend(reading.assign_isolated(targeted[start:start + 10], cache))
    report["split_reading_calls"] = calls

    for edit in pending:
        row = rows[edit["number"]]
        next_number = max((int(u["number"]) for u in row["units"] if "number" in u), default=0) + 1
        for unit in edit["units"]:
            if unit["span"] in edit["defaults"]:
                unit.update(reading=edit["defaults"][unit["span"]], review=[], number=str(next_number))
            if "number" in unit:
                unit["number"] = str(next_number)
                next_number += 1
    if pending:
        reading.project_drafts(pending)
    for edit in pending:
        row = rows[edit["number"]]
        spans = splits[edit["number"]]
        retained = [u for u in row["units"] if tuple(u["span"]) not in spans]
        row["units"] = sorted([*retained, *edit["units"]], key=lambda unit: tuple(unit["span"]))
        if tentative := row.get("tentative_boundary"):
            row["tentative_boundary"] = {
                **tentative, "units": [(*u["span"], u["surface"]) for u in row["units"]],
            }
        retained_ruby = [item for item in row["ruby"] if not any(
            a <= item["span"][0] and item["span"][1] <= b for a, b in spans)]
        row["ruby"] = sorted([*retained_ruby, *edit["ruby"]], key=lambda item: tuple(item["span"]))


def run(source, documents, directory, *, screen_privacy=False, verbose=True, link_repeated=False):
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
    source = {**source, "rows": [
        {**row, "status": FILTERED_HTML_ENTITY}
        if row["status"] == "ready_for_reading" and has_html_entity(row["text"]) else row
        for row in source_rows.values()
    ]}
    source, documents, content_receipt = content.run(source, documents)
    source = {**source, "rows": [
        {**row, "status": "skip_source", "reason": dict(kind=KANGXI_SKIP_KIND, reason=KANGXI_SKIP_NOTE)}
        if row["status"] == "ready_for_reading" and KANGXI_RADICAL.search(row["text"]) else row
        for row in source["rows"]
    ]}
    source_rows = reading.indexed(source)
    eligible = [row for row in source_rows.values() if row["status"] == "ready_for_reading"]
    directory.mkdir(mode=0o700, parents=True, exist_ok=False)

    def record(name, value):
        write_receipt(directory, name, value)
        if verbose:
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
    inventory = repeated.inventories(documents, {row["number"] for row in passed}) if link_repeated else {}
    if inventory:
        drafts = reading.run(screening, repairs, intake, documents=documents, repeated_inventory=inventory)
    else:
        drafts = reading.run(screening, repairs, intake, documents=documents)
    drafts_by_number = reading.indexed(drafts)
    alphabet_skips = {row["number"] for row in intake["rows"] if row["skip"]}
    drafts["rows"] = []
    for number, row in source_rows.items():
        if number in alphabet_skips:
            row = {**row, "status": "skip_alphabet"}
        drafts["rows"].append(drafts_by_number.get(number, row))
    record("04-reading", drafts)
    overrides = rendaku.load_overrides()
    voiced = record("05-rendaku", rendaku.run(drafts, overrides=overrides))
    reviewed = review.run(drafts, voiced, documents, overrides=overrides)
    record("06-katakana-boundary", katakana_boundary.run(reviewed))
    if inventory:
        reviewed["repeated_expressions"] = inventory
    candidates = dictionary_candidates.run(drafts, reviewed, repairs, documents)
    apply_dictionary_join_decisions(reviewed, candidates)
    restore = annotate_skips(reviewed, documents, saved_screening=screening, saved_repairs=repairs)
    attach_skip_annotations(reviewed, restore)
    kana_report = kana_boundary.run(reviewed)
    record("06-reading-review", reviewed)
    record("07-dictionary-candidates", candidates)
    record("08-skip-restore", restore)
    record("09-kana-boundary", kana_report)
    return dict(rows=Counter(row["status"] for row in reviewed["rows"]),
                candidates=Counter(row["status"] for row in candidates["candidates"].values()))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sentences", type=Path, help="JSON rows with stable sentence IDs and privacy status")
    parser.add_argument("documents", type=Path, help="JSON document manifest with source offsets")
    parser.add_argument("directory", type=Path, help="New local receipt directory")
    parser.add_argument("--batch", nargs=2, action="append", default=[], type=Path,
                        metavar=("SENTENCES", "DOCUMENTS"),
                        help="Additional input batch in the same annotation task")
    parser.add_argument("--screen-privacy", action="store_true",
                        help="Screen new selected sentences with their full source documents")
    parser.add_argument("--link-repeated", action="store_true", help="Find repeated expressions for grouped review")
    args = parser.parse_args()
    source = json.loads(args.sentences.read_bytes())
    documents = json.loads(args.documents.read_bytes())
    for sentences_path, documents_path in args.batch:
        source["rows"].extend(json.loads(sentences_path.read_bytes())["rows"])
        documents["documents"].extend(json.loads(documents_path.read_bytes())["documents"])
    print(run(source, documents, args.directory, screen_privacy=args.screen_privacy, link_repeated=args.link_repeated))


if __name__ == "__main__":
    main()
