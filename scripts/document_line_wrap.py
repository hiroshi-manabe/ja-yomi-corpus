"""Find documents with evidence that physical line breaks cut Japanese prose."""

import argparse
from bisect import bisect_right
from collections import Counter
from dataclasses import dataclass
from itertools import pairwise
import json
from pathlib import Path
import re
from threading import local
import unicodedata

from strict_selection import has_sentence_end, is_japanese_letter


NEWLINE = re.compile(r"\r\n|[\n\r]")
LAYOUT_START = re.compile(r"^(?:[-‐–—―*#|｜◆◇■□●○※・▶▷【「『]|[0-9０-９]+[.)）:：])")
LAYOUT_END = re.compile(r"(?:[…‥]|[.．]{2,}|[:：】」』〉》\])）]|[♥♡→↓])$")
DEPENDENT_END = re.compile(r"(?:[、，,]|[てで]も|ないと|について|によって|という|として|ので|けれど|ならば)$")
CLAUSE_END = re.compile(r"(?:[、，]|[てで]も|ないと|ので|けれど(?:も)?|ならば|ながら)$")
HIRAGANA = re.compile(r"[ぁ-ゖ]")
LEXICAL_POS = {"名詞", "動詞", "形容詞", "形状詞", "副詞", "接続詞", "連体詞", "助動詞"}
CONTEXT_SIZE = 24
SUDACHI_INPUT_LIMIT = 49149
LONG_DOCUMENT_CONTEXT = 256
JAPANESE_MARKS = "ーｰ々〻ゝゞヽヾ"
KATAKANA_MARKS = "ーｰヽヾ"
_thread = local()


def core_tokenize(text):
    if not hasattr(_thread, "tokenize"):
        _thread.tokenize = tokenizer()
    return _thread.tokenize(text)


def _katakana(char):
    return char in KATAKANA_MARKS or unicodedata.name(char, "").startswith(
        ("KATAKANA LETTER ", "HALFWIDTH KATAKANA LETTER ")
    )


def _joinable(left, right):
    return ((is_japanese_letter(left) or left in JAPANESE_MARKS)
            and (is_japanese_letter(right) or right in JAPANESE_MARKS)
            and not (_katakana(left) and _katakana(right)))


def has_joined_token(text):
    """Check whether a Sudachi token spans a removable source newline."""
    pieces, boundaries = [], []
    start = deleted = 0
    for gap in NEWLINE.finditer(text):
        left, right = gap.span()
        if not left or right == len(text) or not _joinable(text[left - 1], text[right]):
            continue
        pieces.append(text[start:left])
        boundaries.append(left - deleted)
        start = right
        deleted += right - left
    if not boundaries:
        return False
    pieces.append(text[start:])
    joined = "".join(pieces)

    if len(joined.encode("utf-8")) > SUDACHI_INPUT_LIMIT:
        # Cover every eligible break even when Sudachi cannot accept the whole page.
        for cut in boundaries:
            lo = max(0, cut - LONG_DOCUMENT_CONTEXT)
            hi = cut + LONG_DOCUMENT_CONTEXT
            if any(token.begin() < cut - lo < token.end() for token in core_tokenize(joined[lo:hi])):
                return True
        return False

    for token in core_tokenize(joined):
        i = bisect_right(boundaries, token.begin())
        if i < len(boundaries) and boundaries[i] < token.end():
            return True
    return False


@dataclass(frozen=True)
class Gap:
    line: int
    left: str
    right: str

    @property
    def width(self):
        return len(self.left)


def prose_gaps(text):
    """Yield physically adjacent gaps, keeping blank lines and markers as barriers."""
    lines = [line.strip() for line in NEWLINE.split(text)]
    for line, (left, right) in enumerate(pairwise(lines), 1):
        if (len(left) < 12 or len(right) < 2 or has_sentence_end(left)
                or LAYOUT_START.match(left) or LAYOUT_START.match(right) or LAYOUT_END.search(left)
                or not is_japanese_letter(right[0])
                or 5 * sum(map(is_japanese_letter, left)) < 3 * len(left)):
            continue
        yield Gap(line, left, right)


def split_word(gap, tokenize):
    """Return a dictionary token spanning the line break and whether an edge was orphaned."""
    if not is_japanese_letter(gap.left[-1]):
        return None, False
    left, right = gap.left[-CONTEXT_SIZE:], gap.right[:CONTEXT_SIZE]
    cut = len(left)
    for token in tokenize(left + right):
        if not token.begin() < cut < token.end():
            continue
        pos = token.part_of_speech()
        if token.is_oov() or pos[0] not in LEXICAL_POS or pos[:2] in {("名詞", "数詞"), ("名詞", "固有名詞")}:
            return None, False
        tail, head = tokenize(left)[-1], tokenize(right)[0]
        whole_edges = token.begin() <= tail.begin() and head.end() <= token.end() - cut
        orphan = whole_edges and (
            tail.is_oov() and tail.end() == cut and token.begin() <= tail.begin() and len(tail.surface()) <= 2
            or head.is_oov() and head.begin() == 0 and head.end() <= token.end() - cut and len(head.surface()) <= 2
        )
        if orphan or len(token.surface()) >= 3:
            return token.surface(), orphan
        break
    return None, False


def detect(text, tokenize):
    gaps = list(prose_gaps(text))
    widths = Counter(gap.width for gap in gaps)
    positions = {gap.line: gap for gap in gaps}
    crossings, anchors, continuations, clauses = [], [], [], []
    for gap in gaps:
        word, orphan = split_word(gap, tokenize)
        if word:
            hit = dict(line=gap.line, word=word)
            crossings.append((gap.width, hit))
            if orphan:
                anchors.append(hit)
        if DEPENDENT_END.search(gap.left):
            continuations.append((gap.width, gap.line))
        if len(gap.right) >= 10 and CLAUSE_END.search(gap.left) and len(HIRAGANA.findall(gap.left)) >= 4:
            clauses.append(gap.line)

    reasons = {}
    if anchors:
        reasons["split_word"] = anchors
    if len(clauses) >= 4 and any(c - a <= 12 for a, c in zip(clauses, clauses[2:])):
        reasons["repeated_continuations"] = clauses
    for width, count in widths.items():
        # One repeated width elsewhere in a page is common in headings and cards.
        # Require a physical run at about that width, then corroborate it with prose.
        if count < 4:
            continue
        nearby = {line for line, gap in positions.items() if abs(gap.width - width) <= 1}
        if not any(line + 1 in nearby and line + 2 in nearby for line in nearby):
            continue
        words = [hit for w, hit in crossings if abs(w - width) <= 1]
        syntax = [line for w, line in continuations if abs(w - width) <= 1]
        if len(words) >= 2 or count >= 6 and len(syntax) >= 3:
            reasons["repeated_wrapping"] = dict(width=width, words=words, continuations=syntax)
            break
    return reasons


def tokenizer():
    from sudachipy import Dictionary, SplitMode

    sudachi = Dictionary(dict="core").create()
    return lambda text: sudachi.tokenize(text, SplitMode.C)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("documents", type=Path, help="JSONL records with id and text")
    args = parser.parse_args()
    tokenize = tokenizer()
    with args.documents.open(encoding="utf-8") as stream:
        for record in map(json.loads, stream):
            if evidence := detect(record["text"], tokenize):
                print(json.dumps(dict(id=record["id"], evidence=evidence), ensure_ascii=False))


if __name__ == "__main__":
    main()
