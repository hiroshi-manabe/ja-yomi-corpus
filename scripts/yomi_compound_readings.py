"""Find reviewed compound readings without changing the sentence boundaries."""
from collections import defaultdict
from functools import cache
from pathlib import Path

RULES = Path(__file__).resolve().parents[1] / "lexicon" / "compound-reading-defaults.tsv"


@cache
def rules_by_initial():
    rules = defaultdict(list)
    for line in RULES.read_text(encoding="utf-8").splitlines():
        if line and not line.startswith("#"):
            expression, target, old, new, whole = line.split("\t")
            rules[expression[0]].append((expression, target, old, new, whole))
    return rules


def compound_reading_defaults(text, units, baseline):
    if not baseline:
        return {}
    starts = {start: i for i, (start, _, _) in enumerate(units)}
    ends = {end: i + 1 for i, (_, end, _) in enumerate(units)}
    proposals = defaultdict(set)
    for start, index in starts.items():
        for expression, target, old, new, whole in rules_by_initial().get(text[start:start + 1], ()):
            end = start + len(expression)
            if end not in ends or not text.startswith(expression, start):
                continue
            window = units[index:ends[end]]
            if len(window) < 2 or "".join(surface for _, _, surface in window) != expression:
                continue
            readings = [baseline.get((a, b)) for a, b, _ in window]
            if not all(readings):
                continue
            matches = [
                (a, b) for i, (a, b, surface) in enumerate(window)
                if surface == target and readings[i] == old
                and "".join(readings[:i] + [new] + readings[i + 1:]) == whole
            ]
            if len(matches) == 1:
                proposals[matches[0]].add(new)
    return {span: next(iter(readings)) for span, readings in proposals.items() if len(readings) == 1}
