"""Pinned direct right-center decision on original, adjacent, visible Japanese fragments."""
import hashlib
from pathlib import Path

import line_wrap_candidate as original
import passage_methods
import privacy_context
import source_snapshot as source

ORIGINAL = "fdc6786e97a887a3a2dfc8d954bf093ef5ef6090bb54951fc1fddbc0e5d54179"
GREETINGS = ("こんにちは",)
HSPACE = " \t\u3000"


def hash_file(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def profile():
    if hash_file(original.__file__) != ORIGINAL:
        raise ValueError("The validated direct boundary rule changed")
    return {"format": "ja-yomi-visible-right-center/v1", "source": source.REVISION,
            "rule_sha256": ORIGINAL, "decision_sha256": hash_file(__file__),
            "segmentation_sha256": hash_file(passage_methods.__file__),
            "privacy_context_sha256": hash_file(privacy_context.__file__),
            "source_line_parser_sha256": hash_file(passage_methods.pilot.__file__),
            "private_spans_sha256": hash_file(Path(__file__).with_name("privacy_screen.py")),
            "standalone_predecessor_exceptions": list(GREETINGS), "direct_right_center_only": True}


def flags(parts, hidden, index, source_text):
    if not 0 <= index < len(parts):
        raise IndexError("Invalid center index")
    if index == 0 or index in hidden or index - 1 in hidden:
        return False
    left, center = parts[index - 1], parts[index]
    return left.text not in GREETINGS and original.flags(left.text, source_text[left.end:center.start], center.text)


def possible_start(text, start):
    """Necessary condition for the original one-line gap and last character of its left tail."""
    i = start
    while i and text[i - 1] in HSPACE:
        i -= 1
    if not i or text[i - 1] not in "\r\n":
        return False
    i -= 1
    if i and text[i:i + 1] == "\n" and text[i - 1] == "\r":
        i -= 1
    while i and text[i - 1] in HSPACE:
        i -= 1
    return i > 0 and text[i - 1] in "はもと"


def excluded_ordinals(text, entries):
    possible = []
    for index, entry in entries:
        try:
            entry.recover(text)
        except ValueError:
            raise ValueError("Precision occurrence failed pinned text recovery") from None
        if possible_start(text, entry.start):
            possible.append((index, entry))
    if not possible:
        return []
    parts = list(passage_methods.source_fragments(text))
    lookup = {(p.start, p.end): i for i, p in enumerate(parts)}
    potential = []
    for index, entry in possible:
        i = lookup.get((entry.start, entry.end))
        if i is None:
            raise ValueError("Saved center does not match original source segmentation")
        if flags(parts, (), i, text):
            potential.append((index, i))
    if not potential:
        return []
    hidden = privacy_context.withheld_fragment_indices(text, parts)
    return [index for index, i in potential if flags(parts, hidden, i, text)]
