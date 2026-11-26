"""Shortlist frequent exact surface forms using whole-word and merge evidence."""

import argparse
from collections import Counter, defaultdict
from functools import lru_cache
import gzip
from itertools import islice, product
import json
from pathlib import Path
import re

from sudachipy import SplitMode

from bccwj_benchmark_alignment import KANA, KANJI
from bccwj_full_b import EXCEPTIONS
from bccwj_ruby import dictionary_readings, katakana, width_key
from yomi_alphabet_intake import alphabet_letter
from yomi_lexicon import annotation_dictionary, corrected_reading
from yomi_segmentation import ANNOTATION_POSTPROCESS_VERSION, prepare_annotation, sudachi_versions

MAX_READINGS = 16
KANJI_DIGITS = "〇○◯零一二三四五六七八九壱弐参壹貳參"
KANJI_NUMERAL_UNITS = "十拾百佰陌千仟阡万萬億兆"
KANJI_NUMERAL_SEQUENCE = re.compile(f"[{KANJI_DIGITS}{KANJI_NUMERAL_UNITS}]+")


def records(path):
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8") as stream:
        yield from (json.loads(line) for line in stream)


def component(m):
    pos = m.part_of_speech()
    surface = m.surface()
    observed = "" if m.is_oov() else corrected_reading(surface, katakana(m.reading_form()))
    return surface, pos[:2], pos[5], observed


def component_candidates(lookup, part):
    surface, role, inflection, observed = part
    written = katakana(surface)
    if KANA.fullmatch(written):
        return (written,)

    values = {observed}
    values.update(reading for entry_role, form, reading in lookup(surface)
                  if entry_role == role and form == inflection)
    return tuple(sorted(reading for reading in values if KANA.fullmatch(reading)))


def merged_readings(lookup, layout):
    parts = [component_candidates(lookup, item) for item in layout]
    return {"".join(readings) for readings in islice(product(*parts), MAX_READINGS)}


def shortcut_exclusion(surface):
    for match in KANJI_NUMERAL_SEQUENCE.finditer(surface):
        sequence = match[0]
        if len(sequence) >= 2 and all(char in KANJI_DIGITS for char in sequence):
            return "kanji_digit_sequence"
    if any(char == "〆" or not (KANJI.fullmatch(char) or KANA.fullmatch(char) or char in "ゝゞヽヾ〻")
           for char in surface):
        return "non_kanji_or_kana"
    return None


def benchmark_readings(source, eligible):
    evidence = defaultdict(Counter)
    if source is None:
        return evidence
    for row in records(source):
        surfaces = {(a, b): width_key(surface) for a, b, surface in row["b_units"]}
        for item in row["active_readings"]:
            reading = item.get("reading")
            if not reading or item.get("review") or item.get("status"):
                continue
            surface = surfaces.get(tuple(item["span"]))
            kana = katakana(reading)
            if surface in eligible and KANA.fullmatch(kana):
                evidence[surface][kana] += 1
    return evidence


def measure(source, benchmark, minimum, min_documents):
    dictionary = annotation_dictionary()
    tokenize = dictionary.create().tokenize

    @lru_cache(maxsize=65536)
    def has_reading_target(surface):
        return bool(KANJI.search(surface) or any(map(alphabet_letter, surface)))

    @lru_cache(maxsize=65536)
    def lookup(surface):
        return tuple({(m.part_of_speech()[:2], m.part_of_speech()[5],
                       corrected_reading(surface, katakana(m.reading_form())))
                      for key in {surface, width_key(surface)} for m in dictionary.lookup(key)})

    counts, merges, sentences = Counter(), Counter(), 0
    documents, spellings = defaultdict(set), defaultdict(set)
    layouts, observed = defaultdict(set), defaultdict(set)
    for row in records(source):
        sentences += 1
        text = row["text"]
        raw = tokenize(text, SplitMode.B)
        prepared = prepare_annotation(text, lambda _: raw)
        faces = set(prepared["kaomoji_spans"])
        tags = {m.begin(): m for m in raw if m.begin() < m.end()}
        for start, end, surface in prepared["units"]:
            if (start, end) in faces or not has_reading_target(surface):
                continue
            key = width_key(surface)
            counts[key] += 1
            documents[key].add(row["id"])
            spellings[key].add(surface)
            pieces = []
            cursor = start
            while cursor < end:
                part = tags.get(cursor)
                if part is None or part.end() > end:
                    break
                pieces.append(part)
                cursor = part.end()
            if cursor != end:
                continue
            if len(pieces) > 1:
                merges[key] += 1
                layouts[key].add(tuple(component(part) for part in pieces))
            elif not pieces[0].is_oov():
                observed[key].update(component_candidates(lookup, component(pieces[0])))

    eligible = {s for s, n in counts.items() if n >= minimum and len(documents[s]) >= min_documents}
    bccwj = benchmark_readings(benchmark, eligible)
    rows, excluded = [], []
    for surface in sorted(eligible, key=lambda s: (-counts[s], s)):
        direct = set(dictionary_readings(surface, dictionary))
        for spelling in spellings[surface] - {surface}:
            direct.update(dictionary_readings(spelling, dictionary))
        numeric = EXCEPTIONS.get(surface, ())
        merge_values = set()
        incomplete = False
        # Lexicalized number readings follow the reviewed inventory. Combining
        # counter and numeral readings independently generates invalid forms.
        for layout in (() if numeric else layouts[surface]):
            values = merged_readings(lookup, layout)
            merge_values.update(values)
            incomplete |= not values
        readings = direct | merge_values | observed[surface] | set(bccwj[surface]) | set(numeric)
        item = dict(surface=surface, count=counts[surface], documents=len(documents[surface]),
                    merged_occurrences=merges[surface], dictionary=sorted(direct),
                    from_merge=sorted(merge_values), from_raw_tokens=sorted(observed[surface]),
                    numeric_policy=list(numeric), bccwj=dict(bccwj[surface]), readings=sorted(readings))
        reason = shortcut_exclusion(surface)
        if reason:
            item["reason"] = reason
            excluded.append(item)
        elif len(readings) == 1 and not incomplete and (direct or merge_values or numeric):
            rows.append(item)
        else:
            item["reason"] = ("multiple_readings" if len(readings) > 1 else
                              "incomplete_merge_evidence" if incomplete else "no_dictionary_or_merge_evidence")
            excluded.append(item)

    return dict(sentences=sentences, total_reading_units=sum(counts.values()),
                minimum=minimum, min_documents=min_documents, sudachi=sudachi_versions(),
                annotation_postprocess_version=ANNOTATION_POSTPROCESS_VERSION,
                candidates=rows, excluded=excluded)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="Prepared FineWeb2 JSONL with source text and document IDs")
    parser.add_argument("output", type=Path)
    parser.add_argument("--benchmark", type=Path, help="Optional local BCCWJ reading JSONL")
    parser.add_argument("--minimum", type=int, default=20)
    parser.add_argument("--min-documents", type=int, default=10)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Output already exists")
    if min(args.minimum, args.min_documents) < 1:
        parser.error("Thresholds must be positive")
    report = measure(args.input, args.benchmark, args.minimum, args.min_documents)
    with args.output.open("x", encoding="utf-8") as out:
        json.dump(report, out, ensure_ascii=False, indent=2)
        out.write("\n")
    print(f'{len(report["candidates"])} candidates, {len(report["excluded"])} frequent forms excluded')


if __name__ == "__main__":
    main()
