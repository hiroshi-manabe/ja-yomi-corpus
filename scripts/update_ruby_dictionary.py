"""Refresh the local Sudachi-based ruby dictionary from word or corpus JSONL."""

import argparse
from collections import Counter, defaultdict
import gzip
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from bccwj_benchmark_alignment import KANA, KANJI
from bccwj_ruby import RUBY_DICTIONARY, alignments, dictionary_readings, katakana, latin, reviewed_alignment
from yomi_lexicon import annotation_dictionary, corrected_reading, reviewed_entries


def records(path):
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8") as source:
        for line in source:
            yield json.loads(line)


def update(output, inputs):
    words = defaultdict(set)
    if output.is_file():
        for row in records(output):
            supplied = words[row["surface"]]
            if row.get("supplied") and row.get("reading"):
                supplied.add(row["reading"])
    for row in reviewed_entries():
        words[row["surface"]].add(row["reading"])
    for path in inputs:
        for row in records(path):
            if "surface" in row:
                supplied = words[row["surface"]]
                if row.get("reading"):
                    supplied.add(katakana(row["reading"]))
                continue
            units = row.get("units", row.get("prepared", row.get("b_units", ())))
            for _, _, surface in units:
                if KANJI.search(surface) or any(map(latin, surface)):
                    words[surface]
            for item in row.get("active_readings", ()):
                a, b = item["span"]
                surface = row["text"][a:b]
                if item.get("reading") and (KANJI.search(surface) or any(map(latin, surface))):
                    words[surface].add(katakana(item["reading"]))

    lexicon = annotation_dictionary()
    counts = Counter()
    output.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as scratch:
        staged = Path(scratch) / output.name
        with staged.open("w", encoding="utf-8", newline="\n") as target:
            for surface, supplied in sorted(words.items()):
                supplied = {corrected_reading(surface, kana) for kana in supplied if KANA.fullmatch(kana)}
                readings = set(dictionary_readings(surface, lexicon)) | supplied
                if not readings:
                    print(json.dumps(dict(surface=surface, reading=None, status="no_reading", ruby=[]),
                                     ensure_ascii=False, separators=(",", ":")), file=target)
                    counts["no_reading"] += 1
                for kana in sorted(readings):
                    choices = alignments(surface, kana)
                    if ruby := reviewed_alignment(surface, kana):
                        status = "reviewed"
                    elif len(choices) == 1:
                        status, ruby = "unique", choices[0]
                    else:
                        status, ruby = ("ambiguous" if choices else "no_alignment"), ()
                    row = dict(surface=surface, reading=kana, status=status, ruby=ruby, supplied=kana in supplied)
                    print(json.dumps(row, ensure_ascii=False, separators=(",", ":")), file=target)
                    counts[status] += 1
        staged.chmod(0o600)
        staged.replace(output)
    return counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", nargs="+", type=Path)
    parser.add_argument("--output", type=Path, default=RUBY_DICTIONARY)
    args = parser.parse_args()
    print(json.dumps(update(args.output, args.inputs)))


if __name__ == "__main__":
    main()
