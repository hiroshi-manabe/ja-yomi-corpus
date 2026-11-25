"""Compare dictionary-only merges of adjacent Sudachi B units."""

import argparse
from dataclasses import dataclass
from itertools import chain
import json
from pathlib import Path

from bccwj_ruby import width_key
from yomi_segmentation import LEXICAL_NOUNS, checked_units, guarded_dictionary_span, sudachi_b, sudachi_b_entries

MAX_UNIT_LENGTH = 12
NOMINAL_PARTS = {"名詞", "接頭辞", "接尾辞"}
MERGE_POLICIES = ("dictionary", "reading", "guarded", "contextual", "a-pos", "a-pos-coarse", "contextual-a-pos")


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
    a_pos: bool
    a_pos_coarse: bool
    contextual_a_pos: bool
    registered_a_units: tuple
    original_a_units: tuple


def possible_merges(text, tokens, units, lookup):
    from sudachipy import SplitMode

    a_units = [tuple((width_key(m.surface()), m.part_of_speech())
                     for m in token.split(SplitMode.A, add_single=True)) for token in tokens]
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
            matched = [(tag, a) for tag, kana, a in entries if kana and kana == reading]
            parts = [token.part_of_speech() for token in tokens[i:j + 1]]
            proper = any(tag[:2] == ("名詞", "固有名詞") for tag in parts)
            allowed = ([(tag, a) for tag, a in matched if tag[:2] == ("名詞", "固有名詞")] if proper else matched)
            guarded = (all(tag[0] in NOMINAL_PARTS and tag[1] != "数詞" for tag in parts)
                       and guarded_dictionary_span(text, start, end, [tag for tag, _ in allowed]))
            crosses_affixes = any(left[0] == "接尾辞" and right[0] == "接頭辞"
                                 for left, right in zip(parts, parts[1:]))
            contextual_entries = [a for tag, a in allowed if tag[:2] in LEXICAL_NOUNS
                                  and (proper or tag[:3] != ("名詞", "固有名詞", "人名"))]
            contextual = guarded and not crosses_affixes and bool(contextual_entries)
            registered = tuple(sorted({a for _, _, a in entries if a}))
            original = tuple(chain.from_iterable(a_units[i:j + 1]))
            coarse_original = tuple((part, tag[:2]) for part, tag in original)
            a_pos = original in registered
            a_pos_coarse = any(tuple((part, tag[:2]) for part, tag in option) == coarse_original
                               for option in registered)
            contextual_a_pos = contextual and (not any(contextual_entries) or original in contextual_entries)
            by_start[i].append(Merge(
                j + 1, (start, end, surface), units[i:j + 1],
                tuple(sorted({kana for _, kana, _ in entries})), reading, bool(matched),
                guarded, contextual, a_pos, a_pos_coarse, contextual_a_pos, registered, original,
            ))
    return by_start


def select_merges(units, candidates, policy, *, allowed_units=None):
    """Maximize deleted boundaries with no overlapping replacements."""
    best = [0] * (len(units) + 1)
    choice = [None] * len(units)
    for i in range(len(units) - 1, -1, -1):
        best[i] = best[i + 1]
        for merge in reversed(candidates[i]):
            if allowed_units is not None and merge.unit not in allowed_units:
                continue
            eligible = (policy == "dictionary" or policy == "reading" and merge.reading_matches
                        or policy == "guarded" and merge.guarded
                        or policy == "contextual" and merge.contextual
                        or policy == "a-pos" and merge.a_pos
                        or policy == "a-pos-coarse" and merge.a_pos_coarse
                        or policy == "contextual-a-pos" and merge.contextual_a_pos)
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
                                dictionary_readings=merge.candidate_readings,
                                a_pos=merge.a_pos, a_pos_coarse=merge.a_pos_coarse,
                                registered_a_units=merge.registered_a_units, original_a_units=merge.original_a_units))
            i = merge.end_index
    return dict(units=output, applied=applied)


def compare(text, tokenize, lookup):
    tokens = [token for token in tokenize(text) if token.begin() != token.end()]
    units = checked_units(text, ((t.begin(), t.end(), t.surface()) for t in tokens))
    candidates = possible_merges(text, tokens, units, lookup)
    trials = {policy: select_merges(units, candidates, policy) for policy in MERGE_POLICIES}
    original_joins = {change["unit"] for change in trials["contextual"]["applied"]}
    trials["contextual-a-veto"] = select_merges(units, candidates, "contextual-a-pos",
                                               allowed_units=original_joins)
    return dict(text=text, sudachi_b=units, trials=trials)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="JSONL source with a text field")
    args = parser.parse_args()
    tokenize, lookup = sudachi_b(), sudachi_b_entries(include_a=True)
    with args.source.open(encoding="utf-8") as stream:
        for line in stream:
            source = json.loads(line)
            result = compare(source.pop("text"), tokenize, lookup)
            print(json.dumps(dict(source=source, **result), ensure_ascii=False, separators=(",", ":")))


if __name__ == "__main__":
    main()
