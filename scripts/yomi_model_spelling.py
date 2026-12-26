"""Kana repairs for unverified model output."""
from functools import cache
import re

from bccwj_ruby import dictionary_readings, katakana
from yomi_lexicon import annotation_dictionary


@cache
def _correction_dictionary():
    return annotation_dictionary()


def correct_model_spelling(surface, reading):
    """Apply corpus preferences, then repair unique dictionary-backed spellings."""
    # Match the complete kana suffix, including any attached auxiliaries.
    if surface.startswith(("軽やか", "軽んじ", "軽んず", "軽んぜ")) and reading == "カル" + katakana(surface[1:]):
        return "カロ" + reading[2:]
    if not reading.startswith("ッ") and "ジ" not in reading and "ズ" not in reading:
        return reading
    known = dictionary_readings(surface, _correction_dictionary())
    if not known or reading in known:
        return reading
    # Match against the dictionary instead of enumerating every subset of replacements.
    pattern = reading.replace("ジ", "[ジヂ]").replace("ズ", "[ズヅ]")
    if pattern.startswith("ッ"):
        pattern = "ッ?" + pattern[1:]
    matches = [kana for kana in known if re.fullmatch(pattern, kana)]
    return matches[0] if len(matches) == 1 else reading
