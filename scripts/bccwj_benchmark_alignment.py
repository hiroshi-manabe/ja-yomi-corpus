"""Measure direct transfer of local BCCWJ 1.1 kana to Sudachi B spans."""
import argparse
from collections import Counter, defaultdict
from contextlib import nullcontext
import hashlib
from importlib.metadata import version
import json
from pathlib import Path
import re
import unicodedata
from zipfile import ZipFile

KANJI = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\U00020000-\U000323af々〆〇]")
KANA = re.compile(r"[ぁ-ゖァ-ヺー]+")
TERMINAL = re.compile(r"[。！？!?][」』）】〉》”’）\s]*$")
SOURCE_HASH = "b544546544bfd94f1fee3ccc8d905f72caa4036ed2d40aeac095391c5f4cfeaf"


def sentences(stream, digest):
    block = []
    for raw in stream:
        digest.update(raw)
        row = raw.decode("utf-8").rstrip("\r\n").split("\t")
        if len(row) != 26 or row[9] not in {"B", "I"}:
            raise ValueError("Unexpected enriched SUW row")
        if block and (row[1] != block[-1][1] or row[9] == "B"):
            yield block
            block = []
        block.append(row)
    if block:
        yield block


def source_spans(rows):
    start = int(rows[0][2])
    previous = start
    spans = {}
    for row in rows:
        left, right = map(int, row[2:4])
        surface = row[23]
        if right - left != len(surface) * 10 or right <= left:
            raise ValueError("Invalid original offsets")
        span = ((left - start) // 10, (right - start) // 10)
        if span not in spans:
            if left != previous:
                raise ValueError("Noncontiguous or reordered original spans")
            spans[span] = []
            previous = right
        elif span != next(reversed(spans)) or surface != spans[span][0][23]:
            raise ValueError("Incompatible repeated original span")
        spans[span].append(row)
    return spans


def supported_a_join(morpheme, source_parts):
    """Check the dictionary decomposition of this B token in its actual context."""
    from sudachipy import tokenizer

    parts = morpheme.split(tokenizer.Tokenizer.SplitMode.A)
    if len(parts) < 2:
        return False
    expected = [(m.begin(), m.end(), m.surface(), m.reading_form()) for m in parts]
    return source_parts == expected and "".join(part[3] for part in expected) == morpheme.reading_form()


def align(rows, tokenizer, mode):
    try:
        source = source_spans(rows)
    except ValueError:
        return None, [], {"source_offsets"}
    text = "".join(items[0][23] for items in source.values())
    morphemes = list(tokenizer.tokenize(text, mode))
    units = [(m.begin(), m.end()) for m in morphemes]
    if not units or units[0][0] != 0 or units[-1][1] != len(text) or any(
        a >= b or (i and a != units[i-1][1]) for i, (a, b) in enumerate(units)
    ):
        return text, [], {"sudachi_offsets"}

    output, issues = [], set()
    source_items = iter(source.items())
    (left, right), items = next(source_items)
    for (a, b), morpheme in zip(units, morphemes, strict=True):
        while right <= a:
            (left, right), items = next(source_items)
        contributing = [items]
        starts_inside = left < a
        while right < b:
            (left, right), items = next(source_items)
            contributing.append(items)
        surface = text[a:b]
        if not KANJI.search(surface):
            output.append([a, b, None, "no_kanji"])
            continue
        if starts_inside or right > b:
            issues.add("split_kanji_unit")
            output.append([a, b, None, "review"])
            continue
        entries = [r for group in contributing for r in group]
        if any(r[23] != r[22] and (r[16] == "名詞-数詞" or any(ch.isdecimal() for ch in r[23] + r[22]))
               for r in entries) or any(len(group) > 1 for group in contributing):
            issues.add("number_or_shared_span")
            output.append([a, b, None, "review"])
            continue
        kana = [unicodedata.normalize("NFKC", r[25]) for r in entries]
        if not all(KANA.fullmatch(k) for k in kana):
            issues.add("missing_or_non_kana")
            output.append([a, b, None, "review"])
            continue
        if len(entries) > 1:
            origin = int(rows[0][2])
            parts = [((int(r[2])-origin)//10, (int(r[3])-origin)//10, r[23], reading)
                     for r, reading in zip(entries, kana, strict=True)]
            if not supported_a_join(morpheme, parts):
                issues.add("join_without_a_agreement")
                output.append([a, b, None, "review"])
                continue
        output.append([a, b, "".join(kana), "joined" if len(entries) > 1 else "direct"])
    return text, output, issues


def main():
    from sudachipy import dictionary, tokenizer
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--private-output", type=Path, help="New owner-only JSONL file of eligible candidates")
    args = parser.parse_args()
    sudachi = dictionary.Dictionary(dict="core").create()
    counts = defaultdict(Counter)
    unique = set()
    duplicate = 0
    digest = hashlib.sha256()
    private = nullcontext(None)
    if args.private_output:
        import os
        private = os.fdopen(os.open(args.private_output, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600),
                            "w", encoding="utf-8")
    with private as out, ZipFile(args.archive) as archive, archive.open("core_SUW_with_kana.tsv") as stream:
        for rows in sentences(stream, digest):
            register, sample = rows[0][:2]
            stats = counts[register]
            stats["blocks"] += 1
            stats["source_rows"] += len(rows)
            text, units, issues = align(rows, sudachi, tokenizer.Tokenizer.SplitMode.B)
            stats.update("unit_" + unit[3] for unit in units)
            stats.update(issues)
            if issues:
                stats["alignment_review"] += 1
            if not text or not any(unit[3] != "no_kanji" for unit in units):
                stats["no_verified_kanji_coverage"] += 1
            if not text or rows[0][9] != "B" or not TERMINAL.search(text):
                stats["unverified_sentence_boundary"] += 1
                continue
            stats["marked_and_punctuated"] += 1
            if issues or not any(unit[2] for unit in units):
                continue
            stats["eligible_before_dedup"] += 1
            surface = hashlib.sha256(text.encode()).digest()
            if surface in unique:
                duplicate += 1
                continue
            unique.add(surface)
            stats["eligible_unique"] += 1
            if out:
                print(json.dumps({"register": register, "sample": sample, "source_start": int(rows[0][2]),
                                  "text": text, "units": units}, ensure_ascii=False), file=out)
    if digest.hexdigest() != SOURCE_HASH:
        if args.private_output:
            args.private_output.unlink()
        raise ValueError("Unexpected enriched TSV fingerprint")
    totals = sum(counts.values(), Counter())
    print(json.dumps({"source_sha256": digest.hexdigest(), "sudachipy": version("SudachiPy"),
                      "dictionary": version("SudachiDict-core"), "duplicates": duplicate,
                      "totals": dict(totals), "registers": dict(counts)}, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
