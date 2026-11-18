"""Detect Japanese passages whose original code units show a consistent character-encoding error."""

import re
from functools import lru_cache

from passage_methods import source_fragments


KANJI = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]")
KANA = re.compile(r"[ぁ-ゖ]")
COMMON = re.compile(r"こと|ます|です|ません|する|した|から|という|った|ない|して|いる|なる|られ|とは|ので|てい")


@lru_cache(maxsize=12000)
def jis_level(char):
    try:
        encoded = char.encode("euc_jp")
    except UnicodeEncodeError:
        return 0
    return 2 if len(encoded) == 2 and 0xB0 <= encoded[0] <= 0xCF else 1


def witness(surface):
    """Return newly ordinary ideographs for a strict, reversible conversion of a Japanese fragment."""
    if len(KANA.findall(surface)) < 4 or not COMMON.search(surface):
        return set()
    original = set(KANJI.findall(surface))
    if len(original) < 3 or all(jis_level(c) for c in original):
        return set()
    try:
        data = surface.encode("gb18030")
        decoded = data.decode("euc_jp")
        if decoded.encode("euc_jp") != data or data.decode("gb18030") != surface:
            return set()
    except UnicodeError:
        return set()
    if len(surface) != len(decoded) or KANA.findall(decoded) != KANA.findall(surface):
        return set()
    gain, loss = set(), set()
    non_jis = set()
    for old, new in zip(surface, decoded):
        if old == new or not (KANJI.fullmatch(old) and KANJI.fullmatch(new)):
            continue
        before, after = jis_level(old), jis_level(new)
        if before < 2 and after == 2:
            gain.add(old)
            if before == 0:
                non_jis.add(old)
        elif before == 2 and after < 2:
            loss.add(old)
    return non_jis if len(gain) >= len(loss) + 2 else set()


def document_signal(text):
    try:
        text.encode("euc_jp")
        return False
    except UnicodeEncodeError:
        pass
    fragments = 0
    distinct = set()
    for part in source_fragments(text):
        evidence = witness(part.text)
        if evidence:
            fragments += 1
            distinct.update(evidence)
            if fragments >= 3 and len(distinct) >= 5:
                return True
    return False
