"""Check that a proposal accounts for the Arabic number in a mixed unit."""

from functools import lru_cache
import re

from bccwj_full_b import EXCEPTIONS, numeric_form_key
from bccwj_ruby import kana_anchor_pattern, katakana, width_key
from yomi_optional_readings import ARABIC_NUMERAL


DIGIT_READINGS = (
    "ゼロ レイ マル オー", "イチ イッ ヒト ワン", "ニ フタ ツー トゥー",
    "サン ミ ミッ スリー", "ヨン ヨ ヨッ シ フォー", "ゴ ゴー イツ ファイブ",
    "ロク ロッ ム ムッ シックス", "ナナ シチ セブン", "ハチ ハッ ヤ ヤッ エイト",
    "キュウ ク ココノ ナイン",
)
JAPANESE_DIGITS = "ゼロ イチ ニ サン ヨン ゴ ロク ナナ ハチ キュウ".split()
ENGLISH_DIGITS = "ゼロ ワン ツー スリー フォー ファイブ シックス セブン エイト ナイン".split()
ENGLISH_TEENS = ("テン イレブン トゥエルブ サーティーン フォーティーン フィフティーン "
                 "シックスティーン セブンティーン エイティーン ナインティーン").split()
ENGLISH_TENS = (None, None, "トゥエンティー", "サーティー", "フォーティー", "フィフティー",
                "シックスティー", "セブンティー", "エイティー", "ナインティー")
FUSED_READINGS = {"1st": "ファースト", "2nd": "セカンド", "3rd": "サード", "5th": "フィフス",
                  "8th": "エイス", "9th": "ナインス", "12th": "トゥエルフス", "20歳": "ハタチ"}
KANA_ONLY = re.compile(r"[ァ-ヺー]+")
NUMERIC_REVIEW = "numeric_reading_unverified"


def mixed_arabic_numeral(surface):
    return bool(ARABIC_NUMERAL.search(surface) and any(char.isalpha() for char in surface))


def japanese_integer(digits):
    if not digits or digits[0] == "0" or len(digits) > 16:
        return None
    groups = [digits[max(0, end - 4):end] for end in range(len(digits), 0, -4)]
    reading = []
    for group, scale in reversed(list(zip(groups, ("", "マン", "オク", "チョウ")))):
        if not int(group):
            continue
        for place, char in reversed(list(enumerate(reversed(group)))):
            digit = int(char)
            if digit:
                stem = "" if digit == 1 and place else JAPANESE_DIGITS[digit]
                reading.append(stem + ("", "ジュウ", "ヒャク", "セン")[place])
        reading.append(scale)
    return ("".join(reading).replace("サンヒャク", "サンビャク").replace("ロクヒャク", "ロッピャク")
            .replace("ハチヒャク", "ハッピャク").replace("サンセン", "サンゼン").replace("ハチセン", "ハッセン"))


@lru_cache(maxsize=4096)
def number_pattern(numeral):
    integer, dot, fraction = numeral.replace(",", "").partition(".")
    alternatives = [digit_sequence_pattern(integer)]
    if japanese := japanese_integer(integer):
        alternatives.append(japanese)
        if japanese.endswith(("ャク", "ジュウ")):
            alternatives.append(japanese[:-1] + "ッ")
    if len(integer) == 2 and integer[0] != "0":
        tens, ones = map(int, integer)
        english = ENGLISH_TEENS[ones] if tens == 1 else ENGLISH_TENS[tens] + (ENGLISH_DIGITS[ones] if ones else "")
        alternatives.extend((english, english.replace("ティー", "ティ").replace("トゥ", "ツ")))
    suffix = "テン" + digit_sequence_pattern(fraction) if dot else ""
    return "(?:" + "|".join(alternatives) + ")" + suffix


def digit_sequence_pattern(digits):
    return "".join("(?:" + "|".join(DIGIT_READINGS[int(c)].split()) + ")" for c in digits)


def covers_mixed_numerals(surface, reading):
    """Accept known fused forms or readings with a contribution from every number run."""
    text = width_key(surface)
    if reading in EXCEPTIONS.get(numeric_form_key(text), ()) or reading == FUSED_READINGS.get(text.lower()):
        return True
    patterns = []
    cursor = 0
    for match in ARABIC_NUMERAL.finditer(text):
        patterns.append(non_numeric_pattern(text[cursor:match.start()]))
        patterns.append(number_pattern(match[0]))
        cursor = match.end()
    patterns.append(non_numeric_pattern(text[cursor:]))
    # Match one component at a time so several wildcard gaps do not backtrack across one another.
    positions = {0}
    for pattern in filter(None, patterns):
        part = re.compile(pattern)
        positions = {end for start in positions for end in range(start + 1, len(reading) + 1)
                     if part.fullmatch(reading, start, end)}
        if not positions:
            return False
    return len(reading) in positions


def non_numeric_pattern(surface):
    kana = katakana(surface)
    if KANA_ONLY.fullmatch(kana):
        return kana_anchor_pattern(kana).pattern
    return ".+" if any(char.isalpha() for char in surface) else ""
