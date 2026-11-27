"""Export the complete enriched BCCWJ core as private Sudachi B records."""
import argparse
from bisect import bisect_right
from collections import Counter, defaultdict
import gzip
import hashlib
from importlib.metadata import version
import json
import os
import re
import unicodedata
from pathlib import Path
import tempfile
from zipfile import ZipFile

from bccwj_benchmark_alignment import KANJI, SOURCE_HASH, sentences, supported_a_join


DAY_READINGS = {
    1: ("イチニチ", "ツイタチ", "イッピ"), 2: ("フツカ",), 3: ("ミッカ",),
    4: ("ヨッカ",), 5: ("イツカ",), 6: ("ムイカ",), 7: ("ナノカ",),
    8: ("ヨウカ",), 9: ("ココノカ",), 10: ("トオカ",), 14: ("ジュウヨッカ",),
    20: ("ハツカ",), 24: ("ニジュウヨッカ",),
}
EXCEPTIONS = {f"{day}日": kana for day, kana in DAY_READINGS.items()}
EXCEPTIONS.update({
    "1人": ("ヒトリ",), "2人": ("フタリ",), "1つ": ("ヒトツ",),
    "2つ": ("フタツ",), "3つ": ("ミッツ", "ミツ"), "4つ": ("ヨッツ", "ヨツ"),
    "5つ": ("イツツ",), "6つ": ("ムッツ",), "7つ": ("ナナツ",),
    "8つ": ("ヤッツ",), "9つ": ("ココノツ",), "3つ星": ("ミツボシ",),
    "4つ星": ("ヨツボシ",),
})
NUMBER_LIST_OR_RANGE = re.compile(r"[0-9０-９][ \t　]*[、，,〜～~–—−－‑-][ \t　]*$")
NUMERAL_FORMS = re.compile(r"(?<!\d)([0-9０-９]+)([つツﾂ]星|日|人|[っッｯ]?[つツﾂ])")
COUNTER_WIDTH = str.maketrans("０１２３４５６７８９ツﾂッｯ", "0123456789つつっっ")


def numeric_form_key(surface):
    key = surface.translate(COUNTER_WIDTH)
    return re.sub(r"^([3468])っつ$", r"\1つ", key)


def numeric_readings(text, readings, units=()):
    """Derive lexical spans only when the source readings support the whole form."""
    result = []
    for match in NUMERAL_FORMS.finditer(text):
        a, b = match.span()
        key = numeric_form_key(match[0])
        if key not in EXCEPTIONS:
            continue
        covered = [i for i, item in enumerate(readings) if item["span"][0] < b and a < item["span"][1]]
        pieces = [readings[i] for i in covered]
        if not pieces:
            continue
        # A substring of a larger number, an ordinal or a source word is not
        # evidence of a lexical counter. Retain the original compound intact.
        if key.endswith("日") and NUMBER_LIST_OR_RANGE.search(text[:a]):
            continue
        if a and text[a-1] == "第":
            continue
        if a >= 2 and text[a-1] in ".．・" and text[a-2].isdecimal():
            continue
        if any(start < a < end for start, end, _ in units) or pieces[0]["span"][0] < a:
            continue
        exact = bool(pieces and pieces[0]["span"][0] == a and pieces[-1]["span"][1] == b)
        source_rows = [row for piece in pieces for row in piece["source"]]
        kana = None
        suffix_cut = None
        if exact and all(row[2] for row in source_rows):
            kana = unicodedata.normalize("NFKC", "".join(row[2] for row in source_rows))
        elif text[b:b+1] == "間" and key.endswith("日") and pieces[-1]["span"][1] == b+1:
            last = source_rows[-1]
            if last[0] == "日間" and last[2] in {"カカン", "ニチカン"}:
                kana = "".join(row[2] for row in source_rows)[:-2]
                suffix_cut = {"span": [b, b+1], "reading": "カン"}
        elif key == "2人" and len(source_rows) == 1:
            tail = {"２人組": "フタリグミ", "２人乗り": "フタリノリ"}
            surface, _, original, *_ = source_rows[0]
            if surface in tail and original == tail[surface]:
                kana = "フタリ"
                suffix_cut = {"span": [b, pieces[-1]["span"][1]], "reading": original[3:]}
        if not exact and kana is None:
            continue
        following = unicodedata.normalize("NFKC", text[b:b+2])
        if key.endswith("日") and kana not in EXCEPTIONS[key] and re.fullmatch(r"・[A-Z]", following):
            continue
        if key == "20日" and kana == "ニジュウニチ" and "年間" in text[max(0,a-4):a]:
            continue
        reason = (None if kana in EXCEPTIONS[key] else
                  "source_kana_missing" if kana is None else "source_kana_outside_inventory")
        override = key in {"14日", "24日"} and exact
        result.append({"span": [a, b], "form": key,
                       "reading": EXCEPTIONS[key][0] if override else kana if reason is None else None,
                       "policy_override": override and reason is not None,
                       "suffix_after_source_split": suffix_cut if reason is None else None,
                       "source_kana": kana, "source_spans": covered, "review": None if override else reason})
    return result


def bounded_readings(units, source, splits, joins, numeric):
    """Project readings into B units and retain references for unresolved pieces."""
    from bisect import bisect_left

    if not units:
        return []
    ends = [b for _, b, _ in units]
    evidence = {}
    for index, item in enumerate(source):
        a, b = item["span"]
        rows = item["source"]
        reading = rows[0][2] if len(rows) == 1 else None
        evidence[a, b] = (reading or None, [index])
    for split in splits:
        index = split["source_span"]
        del evidence[tuple(source[index]["span"])]
        for part in split["parts"]:
            evidence[tuple(part["span"])] = (part["reading"], [index])
    for join in joins:
        indices = join["source_spans"]
        for index in indices:
            evidence.pop(tuple(source[index]["span"]), None)
        evidence[tuple(join["span"])] = (join["reading"], indices)
    for item in numeric:
        if not item["reading"]:
            continue
        a, b = item["span"]
        unit = units[bisect_left(ends, a+1)]
        if unit[1] < b and not item["policy_override"]:
            continue
        pieces = [item]
        if item["suffix_after_source_split"]:
            pieces.append(item["suffix_after_source_split"])
        left, right = a, pieces[-1]["span"][1]
        for start, end in list(evidence):
            if left <= start and end <= right:
                del evidence[start, end]
        for part in pieces:
            evidence[tuple(part["span"])] = (part["reading"], item["source_spans"])
    active = []
    for (a, b), (reading, indices) in sorted(evidence.items()):
        first = bisect_left(ends, a+1)
        last = bisect_left(ends, b)
        for start, end, _ in units[first:last+1]:
            clipped = [max(a, start), min(b, end)]
            active.append({"span": clipped, "reading": reading if first == last else None,
                           "source_spans": indices, "review": first != last})
    return active


def merge_numeric_units(text, units, numeric):
    """Apply supported lexical boundaries while retaining the replaced B units."""
    if not units:
        return units, []
    replaced = []
    for item in numeric:
        if not item["reading"]:
            continue
        a, b = item["span"]
        affected = [i for i, (start, end, _) in enumerate(units) if start < b and a < end]
        if not affected:
            continue
        first, last = affected[0], affected[-1]
        before = units[first:last+1]
        left, right = before[0][0], before[-1][1]
        if left != a:
            continue
        if right != b:
            suffix = item["suffix_after_source_split"]
            if suffix is None or suffix["span"] != [b, right]:
                continue
        if len(before) == 1 and right == b:
            continue
        after = [[a, b, text[a:b]]]
        if b < right:
            after.append([b, right, text[b:right]])
        units = units[:first] + after + units[last+1:]
        replaced.append({"span": [a, b], "previous_units": before})
    return units, replaced


KANJI_NUMERAL_RUN = re.compile("[〇零一二三四五六七八九十百千万億兆]+")


def unannotated_numerals(text, rows, origin):
    ranges = []
    for match in KANJI_NUMERAL_RUN.finditer(text):
        surface = match[0]
        if len(surface) < 2:
            continue
        a, b = match.span()
        relevant = [r for r in rows if int(r[2]) < origin+10*b and origin+10*a < int(r[3])]
        if surface == "七五三" and any("シチゴサン" in r[25] for r in relevant):
            continue
        if surface == "一二三" and any("ヒフミ" in r[25] or "固有名詞-人名" in r[16] for r in relevant):
            continue
        if surface == "一二三" and text[max(0,a-2):a] == "加藤":
            continue
        ranges.append([a, b])
    return ranges


def suppress_numerals(active, ranges):
    output = []
    for item in active:
        left, right = item["span"]
        mask = [(max(a,left),min(b,right)) for a,b in ranges if a < right and left < b]
        if not mask:
            output.append(item)
            continue
        cursor = left
        for a,b in mask:
            if cursor < a:
                output.append({**item, "span": [cursor,a], "reading": None, "review": True})
            output.append({**item, "span": [a,b], "reading": None, "review": False,
                           "status": "intentionally_unannotated_numeral"})
            cursor = b
        if cursor < right:
            output.append({**item, "span": [cursor,right], "reading": None, "review": True})
    return output


def convert(rows, tokenize):
    groups = defaultdict(list)
    for row in rows:
        groups[tuple(map(int, row[2:4]))].append(row)
    intervals = sorted(groups)
    origin = intervals[0][0]
    issues = set()
    if list(groups) != intervals:
        issues.add("source_order")
    cursor = origin
    for a, b in intervals:
        records = groups[a, b]
        surface = records[0][23]
        if (a != cursor or b <= a or b-a != 10*len(surface)
                or any(r[23] != surface for r in records)):
            issues.add("source_offsets")
        cursor = b
    text, units = None, None
    empty_tokens = []
    sudachi_kana = {}
    morphemes = {}
    if "source_offsets" not in issues:
        text = "".join(groups[key][0][23] for key in intervals)
        units = []
        for index, morpheme in enumerate(tokenize(text)):
            a, b, surface = morpheme.begin(), morpheme.end(), morpheme.surface()
            if a == b and not surface:
                empty_tokens.append([index, a])
            else:
                units.append([a, b, surface])
                sudachi_kana[a, b] = morpheme.reading_form()
                morphemes[a, b] = morpheme
        if empty_tokens:
            issues.add("sudachi_empty_tokens")
        pos = 0
        for a, b, surface in units:
            if a != pos or b <= a or surface != text[a:b]:
                issues.add("sudachi_offsets")
            pos = b
        if pos != len(text):
            issues.add("sudachi_offsets")

    original_units = []
    if units is not None:
        adjusted = []
        for a, b, surface in units:
            if "日間" in surface:
                original_units.append([a, b, surface])
                start = a
                for match in re.finditer("日間", surface):
                    cut = a + match.end() - 1
                    adjusted.append([start, cut, text[start:cut]])
                    start = cut
                adjusted.append([start, b, text[start:b]])
            else:
                adjusted.append([a, b, surface])
        units = adjusted

    cuts = {u[1] for u in units or ()}
    internal_cuts = sorted(cuts)
    readings = []
    derived_source_splits = []
    units_by_start = {a: (b, surface) for a, b, surface in units or ()}
    for a, b in intervals:
        entries = groups[a, b]
        left, right = (a-origin)//10, (b-origin)//10
        surface = entries[0][23]
        flags = []
        i = bisect_right(internal_cuts, left)
        if i < len(internal_cuts) and internal_cuts[i] < right and (KANJI.search(surface) or any(r[25] for r in entries) and not surface.isdecimal()):
            original_kana = entries[0][25]
            split = []
            cursor = left
            if len(entries) == 1 and original_kana:
                while cursor < right and cursor in units_by_start:
                    end, piece = units_by_start[cursor]
                    reading = sudachi_kana.get((cursor, end))
                    if not reading or end > right:
                        break
                    split.append({"span": [cursor, end], "reading": reading})
                    cursor = end
            if cursor == right and len(split) > 1 and "".join(item["reading"] for item in split) == original_kana:
                derived_source_splits.append({"source_span": len(readings), "parts": split})
            else:
                flags.append("reading_crosses_b_boundary")
        if len(entries) > 1:
            flags.append("shared_original_span")
        if KANJI.search(surface) and any(not r[25] for r in entries):
            flags.append("missing_kanji_kana")
        issues.update(flags)
        readings.append({
            "span": [left, right] if text is not None else None,
            "original": [a, b],
            "source": [[r[23], r[22], r[25], r[24], int(r[4]), int(r[5]), int(r[6])] for r in entries],
            "review": flags,
        })
    joins = []
    starts = {r["span"][0]: i for i, r in enumerate(readings)} if text is not None else {}
    ends = {r["span"][1]: i+1 for i, r in enumerate(readings)} if text is not None else {}
    for a, b, surface in units or ():
        if a not in starts or b not in ends or not KANJI.search(surface) or (a, b) not in morphemes:
            continue
        left, right = starts[a], ends[b]
        if right-left < 2:
            continue
        sources = readings[left:right]
        if any(len(piece["source"]) != 1 for piece in sources):
            continue
        parts = [(x, y, r["source"][0][0], unicodedata.normalize("NFKC", r["source"][0][2]))
                 for r in sources for x, y in [r["span"]]]
        if supported_a_join(morphemes[a, b], parts):
            joins.append({"span": [a, b], "reading": "".join(p[3] for p in parts),
                          "source_spans": list(range(left, right))})
    exceptions = numeric_readings(text, readings, units) if text is not None else []
    for item in exceptions:
        if item["reading"] is None:
            continue
        for index in item["source_spans"]:
            source_span = readings[index]
            if source_span["span"] == item["span"] and "reading_crosses_b_boundary" in source_span["review"]:
                source_span["review"].remove("reading_crosses_b_boundary")
        suffix = item["suffix_after_source_split"]
        if suffix is not None:
            index = item["source_spans"][-1]
            source_span = readings[index]
            if "reading_crosses_b_boundary" in source_span["review"]:
                source_span["review"].remove("reading_crosses_b_boundary")
    if not any("reading_crosses_b_boundary" in item["review"] for item in readings):
        issues.discard("reading_crosses_b_boundary")
    if any(item["review"] for item in exceptions):
        issues.add("numeric_exception_review")
    units, numeric_unit_merges = merge_numeric_units(text, units, exceptions)
    numeral_ranges = unannotated_numerals(text, rows, origin) if text is not None else []
    active = suppress_numerals(bounded_readings(units, readings, derived_source_splits, joins, exceptions),
                               numeral_ranges)
    return {
        "unannotated_kanji_numerals": numeral_ranges,
        "numeric_unit_merges": numeric_unit_merges,
        "active_readings": active,
        "numeric_reading_spans": exceptions,
        "derived_source_splits": derived_source_splits,
        "dictionary_supported_b_joins": joins,
        "original_sudachi_units_at_policy_splits": original_units,
        "sample": rows[0][1], "register": rows[0][0], "original_start": origin,
        "sentence_start": rows[0][9], "text": text, "b_units": units,
        "sudachi_empty_tokens": empty_tokens, "readings": readings, "review": sorted(issues),
    }


def main():
    from sudachipy import dictionary, tokenizer
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("archive", type=Path)
    cli.add_argument("output", type=Path, help="New private .jsonl.gz file")
    args = cli.parse_args()
    model = dictionary.Dictionary(dict="core").create()
    digest = hashlib.sha256()
    counts = Counter()
    with tempfile.TemporaryDirectory(dir=args.output.parent) as tmp:
        staged = Path(tmp) / "core.jsonl.gz"
        with gzip.open(staged, "wt", encoding="utf-8", compresslevel=3) as out, ZipFile(args.archive) as archive:
            with archive.open("core_SUW_with_kana.tsv") as stream:
                for rows in sentences(stream, digest):
                    record = convert(rows, lambda text: model.tokenize(text, tokenizer.Tokenizer.SplitMode.B))
                    counts["blocks"] += 1
                    stored_rows = sum(len(span["source"]) for span in record["readings"])
                    if stored_rows != len(rows):
                        raise ValueError("Source reading rows lost")
                    counts["source_rows"] += stored_rows
                    if record["b_units"] is not None:
                        counts["tokenized_blocks"] += 1
                        counts["b_units"] += len(record["b_units"])
                    counts["unannotated_kanji_numeral_runs"] += len(record["unannotated_kanji_numerals"])
                    missing = sum(x["reading"] is None and not x.get("status") and
                                  bool(KANJI.search(record["text"][slice(*x["span"])]))
                                  for x in record["active_readings"])
                    counts["missing_kanji_reading_spans"] += missing
                    counts["blocks_missing_kanji_readings"] += bool(missing)
                    counts["numeric_unit_merges"] += len(record["numeric_unit_merges"])
                    counts["active_readings_needing_split"] += sum(x["review"] for x in record["active_readings"])
                    counts["dictionary_supported_b_joins"] += len(record["dictionary_supported_b_joins"])
                    counts["verified_source_splits"] += len(record["derived_source_splits"])
                    counts["duration_units_split"] += len(record["original_sudachi_units_at_policy_splits"])
                    for item in record["numeric_reading_spans"]:
                        counts["numeric_policy_overrides"] += item["policy_override"]
                        counts["numeric_exception_occurrences"] += 1
                        counts["numeric_exception_unresolved" if item["review"] else "numeric_exception_resolved"] += 1
                    flags = record["review"]
                    if not {"source_offsets", "sudachi_offsets"}.intersection(flags):
                        counts["exact_b_blocks"] += 1
                    counts["review_blocks" if flags else "unflagged_blocks"] += 1
                    counts.update(flags)
                    print(json.dumps(record, ensure_ascii=False, separators=(",", ":")), file=out)
        if digest.hexdigest() != SOURCE_HASH:
            raise ValueError("Unexpected enriched TSV fingerprint")
        staged.chmod(0o600)
        os.link(staged, args.output)
    print(json.dumps({"counts": dict(counts), "source": digest.hexdigest(),
                      "sudachipy": version("SudachiPy"), "dictionary": version("SudachiDict-core")},
                     indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
