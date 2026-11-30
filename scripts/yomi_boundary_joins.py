"""Apply exact token joins approved through corpus review."""
from functools import cache
import json
from pathlib import Path
import re

JOIN_FILE = Path(__file__).resolve().parents[1] / "lexicon/boundary-joins.json"
DICTIONARY_JOIN_FILE = JOIN_FILE.with_name("dictionary-boundary-joins.json")
RULES = {"kakaku-com": ("価格", ".com")}
DOMAIN_PREFIX = re.compile(r"[A-Za-z0-9._\-\u3400-\u9fff]$")
DOMAIN_SUFFIX = re.compile(r"(?:[A-Za-z0-9_\-]|\.[A-Za-z0-9])")


@cache
def approved_boundary_joins(path=JOIN_FILE):
    rules = json.loads(path.read_bytes())
    if not isinstance(rules, list) or any(rule not in RULES for rule in rules):
        raise ValueError("Unknown approved boundary join")
    return tuple(dict.fromkeys(rules))


def join_matches(text, units, rule):
    left, right = RULES[rule]
    for first, second in zip(units, units[1:]):
        start, cut, a = first
        boundary, end, b = second
        if (a == left and b == right and boundary == cut
                and not DOMAIN_PREFIX.search(text[max(0, start - 1):start])
                and not DOMAIN_SUFFIX.match(text, end)):
            yield start, cut, end


def join_units(text, units, rule):
    cuts = {cut for _, cut, _ in join_matches(text, units, rule)}
    return merge_cuts(text, units, cuts)


def merge_cuts(text, units, cuts):
    if not cuts:
        return units
    result = []
    for start, end, surface in units:
        if start in cuts:
            lo, _, _ = result.pop()
            result.append((lo, end, text[lo:end]))
        else:
            result.append((start, end, surface))
    return result


def token_signature(token):
    return [token.surface(), token.reading_form(), list(token.part_of_speech())]


@cache
def dictionary_join_index(path=DICTIONARY_JOIN_FILE):
    index = {}
    if path.exists():
        for rule in json.loads(path.read_bytes()):
            index.setdefault(rule["tokens"][0][0], []).append(rule)
    return index


def apply_dictionary_joins(text, units, raw):
    rules = dictionary_join_index()
    if not rules:
        return units
    raw = tuple(raw)
    offsets = {(a, b) for a, b, _ in units}
    cuts = set()
    for start, first in enumerate(raw):
        for rule in rules.get(first.surface(), ()):
            tokens = raw[start:start + len(rule["tokens"])]
            if ([token_signature(token) for token in tokens] == rule["tokens"]
                    and all((token.begin(), token.end()) in offsets for token in tokens)):
                cuts.add(tokens[rule["cut"]].begin())
    return merge_cuts(text, units, cuts)
