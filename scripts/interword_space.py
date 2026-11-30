"""Detect horizontal spaces that split a dictionary word inside Japanese prose."""
import re

from document_line_wrap import JAPANESE_MARKS, LEXICAL_POS, core_tokenize
from strict_selection import is_japanese_letter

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
    """True if joining a Japanese-space-Japanese gap absorbs an unknown token."""
    gaps, chunks = [], []
    preceding = removed = 0
    for space in SPACES.finditer(text):
        start, end = space.span()
        if not start or end == len(text) or not (_japanese(text[start - 1]) and _japanese(text[end])):
            continue
        chunks.append(text[preceding:start])
        gaps.append((start, end, start - removed))
        preceding = end
        removed += end - start
    if not gaps:
        return False
    chunks.append(text[preceding:])
    joined = [token for token in core_tokenize("".join(chunks))
              if not token.is_oov() and token.part_of_speech()[0] in LEXICAL_POS
              and token.part_of_speech()[:2] != ("名詞", "数詞")]
    if not any(token.begin() < cut < token.end() for _, _, cut in gaps for token in joined):
        return False
    unknown = [token for token in core_tokenize(text) if token.is_oov()]
    for start, end, cut in gaps:
        for token in joined:
            left, right = cut - token.begin(), token.end() - cut
            if left > 0 and right > 0 and any(
                (part.end() == start and start - part.begin() <= left)
                or (part.begin() == end and part.end() - end <= right)
                for part in unknown
            ):
                return True
    return False
