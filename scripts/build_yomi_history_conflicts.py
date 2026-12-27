"""Build a compact JMdict veto list for candidate Sudachi history readings."""

import argparse
import json
from collections import defaultdict
from pathlib import Path

from bccwj_ruby import katakana
from sudachipy import Config, Dictionary
from yomi_lexicon import GENERATED
from yomi_reading_history import CONFLICTS, eligible_spelling, stem_splits
from yomi_sudachi_core import annotation_system_dictionary


def conflicts(words, dictionary):
    readings = defaultdict(set)
    for entry in words:
        for spelling in entry["kanji"]:
            word = spelling["text"]
            if not eligible_spelling(word):
                continue
            for kana in entry["kana"]:
                applies = kana["appliesToKanji"]
                if "*" in applies or word in applies:
                    readings[word].add(katakana(kana["text"]))

    for word, allowed in sorted(readings.items()):
        # A project-only entry cannot qualify. Enumerate only readings backed
        # by the system dictionary, independent of the live review history.
        entries = dictionary.lookup(word)
        if entries:
            candidates = {katakana(m.reading_form()) for m in entries}
        else:
            candidates = {katakana(m.reading_form() + ending)
                          for stem, ending in stem_splits(word) for m in dictionary.lookup(stem)
                          if m.part_of_speech()[0] in ("動詞", "形容詞")}
        for reading in sorted(candidates):
            if allowed != {reading}:
                yield word, reading


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("jmdict", type=Path, help="jmdict-simplified JSON")
    parser.add_argument("--output", type=Path, default=CONFLICTS)
    args = parser.parse_args()
    source = json.loads(args.jmdict.read_bytes())
    system = Dictionary(dict=str(annotation_system_dictionary(GENERATED)), config=Config(user=[]))
    with args.output.open("w", encoding="utf-8") as output:
        print("# JMdict conflicts with Sudachi history defaults. See docs/reading-and-review.md for attribution.", file=output)
        print("# JMdict date", source["dictDate"], file=output)
        for surface, candidate in conflicts(source["words"], system):
            print(surface, candidate, sep="\t", file=output)
