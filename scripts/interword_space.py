"""Detect horizontal spaces that split an annotation unit inside Japanese prose."""
import re
from bisect import bisect_right

from document_line_wrap import JAPANESE_MARKS, LEXICAL_POS
from strict_selection import is_japanese_letter
from yomi_segmentation import prepare_annotation, selection_sudachi_b

SPACES = re.compile(r"[ \t\u00a0\u202f\u3000]+")


def _japanese(char):
    return is_japanese_letter(char) or char in JAPANESE_MARKS


def proposed_word_join(source, compact, tokenize):
    """Verify a proposed join across horizontal gaps inside attested Japanese words."""
    gaps = list(SPACES.finditer(source))
    if (not gaps or SPACES.sub("", source) != compact or any(
            not gap.start() or gap.end() == len(source)
            or not (_japanese(source[gap.start() - 1]) and _japanese(source[gap.end()]))
            for gap in gaps)):
        return False
    tokens = [token for token in tokenize(compact)
              if not token.is_oov() and token.part_of_speech()[0] in LEXICAL_POS
              and token.part_of_speech()[:2] not in {("名詞", "数詞"), ("名詞", "固有名詞")}]
    removed = 0
    for gap in gaps:
        cut = gap.start() - removed
        if not any(token.begin() < cut < token.end() for token in tokens):
            return False
        removed += gap.end() - gap.start()
    return True


def restores_word(text):
    """Check whether an annotation unit crosses a temporarily removed space."""
    gaps, chunks = [], []
    preceding = removed = 0
    for space in SPACES.finditer(text):
        start, end = space.span()
        if not start or end == len(text) or not (_japanese(text[start - 1]) and _japanese(text[end])):
            continue
        chunks.append(text[preceding:start])
        gaps.append(start - removed)
        preceding = end
        removed += end - start
    if not gaps:
        return False
    chunks.append(text[preceding:])
    prepared = prepare_annotation("".join(chunks), selection_sudachi_b)
    for start, end, _ in prepared["units"]:
        index = bisect_right(gaps, start)
        if index < len(gaps) and gaps[index] < end:
            return True
    return False
