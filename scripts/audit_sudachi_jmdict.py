"""Compare JMdict spellings and readings with Sudachi B and audit core kana."""
import argparse
import json
from importlib.resources import files
from mmap import ACCESS_READ, mmap
from pathlib import Path
from struct import unpack_from

from sudachipy import SplitMode

from bccwj_ruby import KANA, KANJI, alignments, katakana
from yomi_lexicon import annotation_dictionary
from yomi_sudachi_core import lexicon_offsets, length_prefix, utf16_span


def core_pairs():
    path = files("sudachidict_core").joinpath("resources", "system.dic")
    with path.open("rb") as stream, mmap(stream.fileno(), 0, access=ACCESS_READ) as data:
        _, _, ids_start, ids_size = lexicon_offsets(data)
        params = ids_start + ids_size + 4
        count, = unpack_from("<I", data, params - 4)
        table = params + count * 6
        for index in range(count):
            offset, = unpack_from("<I", data, table + 4 * index)
            a, b = utf16_span(data, offset)
            surface = data[a:b].decode("utf-16-le")
            if not any("ぁ" <= ch <= "ヿ" for ch in surface):
                continue
            _, cursor = length_prefix(data, b)
            _, end = utf16_span(data, cursor + 2)
            a, b = utf16_span(data, end + 4)
            yield surface, data[a:b].decode("utf-16-le") or surface


def audit(jmdict, dictionary):
    tokenizer = dictionary.create()
    pairs = {}
    gaps = []
    reading_gaps = []
    split_reading_gaps = []
    common = set()
    for word in jmdict["words"]:
        for spelling in word["kanji"] or [{"text": "", "common": False}]:
            surface = spelling["text"]
            for kana in word["kana"]:
                if "*" not in kana["appliesToKanji"] and surface not in kana["appliesToKanji"]:
                    continue
                key = surface or kana["text"]
                pairs.setdefault(key, set()).add(katakana(kana["text"]))
                if spelling["common"] or not surface and kana["common"]:
                    common.add(key)
    for surface, readings in pairs.items():
        tokens = tokenizer.tokenize(surface, SplitMode.B)
        if len(tokens) != 1 or tokens[0].is_oov():
            gaps.append([surface, sorted(readings), [unit.surface() for unit in tokens]])
            if len(tokens) < 2:
                continue
            parts = [[unit.surface(), katakana(unit.reading_form())] for unit in tokens]
            joined = "".join(reading for _, reading in parts)
            if joined not in readings and all(KANA.fullmatch(reading) for _, reading in parts):
                split_reading_gaps.append({
                    "surface": surface, "parts": parts, "jmdict": sorted(readings),
                    "common": surface in common, "has_oov": any(unit.is_oov() for unit in tokens),
                })
        elif tokens[0].reading_form() not in readings:
            reading_gaps.append([surface, tokens[0].reading_form(), sorted(readings)])
    invalid = [
        [surface, reading, sorted(r for r in pairs.get(surface, ()) if alignments(surface, r))]
        for surface, reading in sorted(set(core_pairs()))
        if (surface in pairs or KANJI.search(surface)) and reading not in pairs.get(surface, ())
        and not alignments(surface, katakana(reading))
    ]
    return {"version": jmdict["version"], "surfaces": len(pairs), "segmentation_gaps": gaps,
            "selected_reading_gaps": reading_gaps, "split_reading_gaps": split_reading_gaps,
            "kana_mismatches": invalid}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("jmdict", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    report = audit(json.loads(args.jmdict.read_bytes()), annotation_dictionary())
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")


if __name__ == "__main__":
    main()
