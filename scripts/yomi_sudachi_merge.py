"""Compare dictionary-only merges of adjacent Sudachi B units."""

import argparse
from dataclasses import dataclass
import json
from pathlib import Path

from yomi_segmentation import LEXICAL_NOUNS, checked_units, guarded_dictionary_span, sudachi_b, sudachi_b_entries

MAX_UNIT_LENGTH = 12
NOMINAL_PARTS = {"名詞", "接頭辞", "接尾辞"}
MERGE_POLICIES = ("dictionary", "reading", "guarded", "contextual")


@dataclass
class Merge:
    end_index: int
    unit: tuple
    before: list
    candidate_readings: tuple
    original_reading: str
    reading_matches: bool
    guarded: bool
    contextual: bool


def possible_merges(text, tokens, units, lookup):
    by_start = [[] for _ in units]
    for i, unit in enumerate(units):
        start = unit[0]
        for j in range(i, len(units)):
            _, end, part = units[j]
            if end - start > MAX_UNIT_LENGTH or not any(c.isalnum() for c in part):
                break
            if i == j:
                continue
            surface = text[start:end]
            entries = lookup(surface)
            if not entries:
                continue
            reading = "".join(token.reading_form() for token in tokens[i:j + 1])
            matched = [tag for tag, kana in entries if kana and kana == reading]
            parts = [token.part_of_speech() for token in tokens[i:j + 1]]
            proper = any(tag[:2] == ("名詞", "固有名詞") for tag in parts)
            allowed = ([tag for tag in matched if tag[:2] == ("名詞", "固有名詞")] if proper else matched)
            guarded = (all(tag[0] in NOMINAL_PARTS and tag[1] != "数詞" for tag in parts)
                       and guarded_dictionary_span(text, start, end, allowed))
            crosses_affixes = any(left[0] == "接尾辞" and right[0] == "接頭辞"
                                 for left, right in zip(parts, parts[1:]))
            contextual = (guarded and not crosses_affixes
                          and any(tag[:2] in LEXICAL_NOUNS and
                                  (proper or tag[:3] != ("名詞", "固有名詞", "人名")) for tag in allowed))
            by_start[i].append(Merge(j + 1, (start, end, surface), units[i:j + 1],
                                    tuple(sorted({kana for _, kana in entries})), reading,
                                    bool(matched), guarded, contextual))
    return by_start


def select_merges(units, candidates, policy):
    """Maximize deleted boundaries with no overlapping replacements."""
    best = [0] * (len(units) + 1)
    choice = [None] * len(units)
    for i in range(len(units) - 1, -1, -1):
        best[i] = best[i + 1]
        for merge in reversed(candidates[i]):
            eligible = (policy == "dictionary" or policy == "reading" and merge.reading_matches
                        or policy == "guarded" and merge.guarded
                        or policy == "contextual" and merge.contextual)
            gain = merge.end_index - i - 1 + best[merge.end_index]
            if eligible and gain > best[i]:
                best[i], choice[i] = gain, merge

    output, applied = [], []
    i = 0
    while i < len(units):
        merge = choice[i]
        if merge is None:
            output.append(units[i])
            i += 1
        else:
            output.append(merge.unit)
            applied.append(dict(unit=merge.unit, before=merge.before, reading=merge.original_reading,
                                dictionary_readings=merge.candidate_readings))
            i = merge.end_index
    return dict(units=output, applied=applied)


def compare(text, tokenize, lookup):
    tokens = [token for token in tokenize(text) if token.begin() != token.end()]
    units = checked_units(text, ((t.begin(), t.end(), t.surface()) for t in tokens))
    candidates = possible_merges(text, tokens, units, lookup)
    return dict(text=text, sudachi_b=units,
                trials={policy: select_merges(units, candidates, policy) for policy in MERGE_POLICIES})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="JSONL source with a text field")
    args = parser.parse_args()
    tokenize, lookup = sudachi_b(), sudachi_b_entries()
    with args.source.open(encoding="utf-8") as stream:
        for line in stream:
            source = json.loads(line)
            result = compare(source.pop("text"), tokenize, lookup)
            print(json.dumps(dict(source=source, **result), ensure_ascii=False, separators=(",", ":")))


if __name__ == "__main__":
    main()
