"""Replay only boundary shifts, using contrasting BCCWJ contexts as evidence."""

import argparse
from collections import Counter, defaultdict
from functools import lru_cache
from itertools import pairwise
import json
from pathlib import Path
import sys

from yomi_hybrid import Support, blocks, cached_proposals, combine
from yomi_ngram import digest, snapshot_units
from yomi_segmentation import sudachi_b, sudachi_b_tags, sudachi_versions

MIN_SOURCES = 3
NO_SHIFTS = {"protected_boundary", "not_dictionary_b"}


def shifts(directory, cache, support, counts):
    for number, (source, proposal) in enumerate(cached_proposals(directory, cache), 1):
        counts["sentences"] += 1
        text, baseline, preferred = (proposal[key] for key in ("text", "baseline", "preferred"))
        regions = list(blocks(text, baseline, preferred))
        _, decisions = combine(text, baseline, preferred, proposal["raw"], support,
                               numeric_spans=proposal["numeric_spans"])
        reasons = {r["start"]: r["reason"] for r in decisions}
        for index, (old, new) in enumerate(regions):
            if old == new or len(old) != len(new):
                continue
            counts["shift_proposals"] += 1
            start, end = old[0][0], old[-1][1]
            reason = reasons[start]
            if reason in NO_SHIFTS:
                counts[reason] += 1
                continue
            if any(text[p - 1].isdecimal() and text[p].isdecimal() for p, _, _ in new[1:]):
                counts["inside_decimal"] += 1
                continue
            counts["eligible_shifts"] += 1
            left = regions[index - 1][0][-1][2] if index else None
            right = regions[index + 1][0][0][2] if index + 1 < len(regions) else None
            yield dict(number=number, source=source, start=start, end=end, phrase=text[start:end],
                       before=tuple(unit[2] for unit in old), after=tuple(unit[2] for unit in new),
                       neighbors=(left, right), context=text[max(0, start - 25):end + 25])


def outer_support(row, support):
    old, new = row["before"], row["after"]
    left, right = row["neighbors"]
    counts = support.pairs
    return ((counts.get((left, new[0]), 0), counts.get((left, old[0]), 0)),
            (counts.get((new[-1], right), 0), counts.get((old[-1], right), 0)))


def lexical_anchor(neighbor):
    return neighbor is not None and any(c.isalnum() for c in neighbor)


def external_advantage(row, outer):
    return any(lexical_anchor(neighbor) and new >= MIN_SOURCES and new >= 3 * max(1, old)
               for neighbor, (new, old) in zip(row["neighbors"], outer, strict=True))


def analogous_keys(units, kind):
    left, right = units
    return ((left, kind(right)), (kind(left), right))


def collect_evidence(inputs, rows, seeds, kind):
    phrases = defaultdict(set)
    for row in rows:
        phrase = row["phrase"]
        phrases[phrase[0]].add(phrase)
    needed_left, needed_right = defaultdict(set), defaultdict(set)
    for row in seeds:
        for units in (row["before"], row["after"]):
            (word, tag), (other_tag, other_word) = analogous_keys(units, kind)
            if tag:
                needed_left[word].add(tag)
            if other_tag:
                needed_right[other_word].add(other_tag)

    examples = defaultdict(list)
    left_examples, right_examples = defaultdict(set), defaultdict(set)
    tokenize = sudachi_b()
    for path in inputs:
        for number, record, units in snapshot_units(path, tokenize):
            source = (record.get("register"), record["sample"]) if "sample" in record else (
                path.name, record.get("id", number))
            text = record["text"]
            by_start = {a: i for i, (a, _, _) in enumerate(units)}
            by_start[len(text)] = len(units)
            surfaces = [word for _, _, word in units]
            for i, (start, _, word) in enumerate(units):
                for phrase in phrases.get(word[0], ()):
                    j = by_start.get(start + len(phrase))
                    if j is not None and text.startswith(phrase, start):
                        context = (surfaces[i - 1] if i else None, surfaces[j] if j < len(units) else None)
                        examples[phrase].append((source, tuple(surfaces[i:j]), context))
            for left, right in pairwise(surfaces):
                if left in needed_left and (tag := kind(right)) in needed_left[left]:
                    left_examples[left, tag].add(source)
                if right in needed_right and (tag := kind(left)) in needed_right[right]:
                    right_examples[tag, right].add(source)
    return examples, left_examples, right_examples


def similar_context(query, witness, kind):
    if query == witness:
        return True
    for i in (0, 1):
        anchor, other = query[i], query[1 - i]
        if anchor != witness[i] or not lexical_anchor(anchor) or other is None or witness[1 - i] is None:
            continue
        if (tag := kind(other)) and tag == kind(witness[1 - i]):
            return True
    return False


def contextual_votes(row, examples, kind):
    votes = defaultdict(set)
    for source, units, context in examples:
        if similar_context(row["neighbors"], context, kind):
            votes[source].add(units)
    candidate = {row["after"]}
    supporting = sum(options == candidate for options in votes.values())
    return supporting, len(votes) - supporting


def supported_shift(supporting, competing):
    return supporting >= MIN_SOURCES and supporting >= 9 * competing


def trial(directory, cache, inputs):
    metadata = json.loads((directory / "metadata.json").read_text(encoding="utf-8"))
    if ([digest(path) for path in inputs] != [s["sha256"] for s in metadata["snapshots"]]
            or metadata["sudachi"] != sudachi_versions()):
        raise ValueError("Use the model's training snapshots and Sudachi version")
    support = Support.load(directory)
    tags = sudachi_b_tags()

    @lru_cache(maxsize=65536)
    def kind(word):
        return tuple(sorted({tag[:2] for tag in tags(word)}))

    counts = Counter()
    rows = list(shifts(directory, cache, support, counts))
    for row in rows:
        row["outer_counts"] = outer_support(row, support)
        row["can_use_analogues"] = (len(row["after"]) == 2 and external_advantage(row, row["outer_counts"]))
    seeds = [r for r in rows if r["can_use_analogues"]]
    examples, left_examples, right_examples = collect_evidence(inputs, rows, seeds, kind)
    counts["eligible_for_analogues"] = len(seeds)
    for row in rows:
        witnesses = examples[row["phrase"]]
        seen = {source for source, units, _ in witnesses if units == row["after"]}
        votes = contextual_votes(row, witnesses, kind)
        row["attested_sources"], row["context_votes"] = len(seen), votes
        counts["shifts_with_attested_path"] += bool(seen)
        exact = supported_shift(*votes)
        count_pairs = []
        analogue = False
        if row["can_use_analogues"]:
            for units in (row["before"], row["after"]):
                left, right = analogous_keys(units, kind)
                count_pairs.append((len(left_examples.get(left, ())), len(right_examples.get(right, ()))))
            before, after = count_pairs
            analogue = min(after) >= MIN_SOURCES and min(after) >= min(before)
        row.update(direct_accept=exact, analogue_accept=analogue, analogue_counts=count_pairs)
        counts["direct_accepts"] += exact
        counts["analogue_accepts"] += analogue
    return counts, rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", type=Path)
    parser.add_argument("cache", type=Path)
    parser.add_argument("snapshots", type=Path, nargs="+")
    args = parser.parse_args()
    counts, rows = trial(args.model, args.cache, args.snapshots)
    print(json.dumps(counts), file=sys.stderr)
    for row in rows:
        print(json.dumps(row, ensure_ascii=False))


if __name__ == "__main__":
    main()
