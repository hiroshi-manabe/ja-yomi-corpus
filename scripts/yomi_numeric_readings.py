"""Reading-dependent rules for numeric units."""

import re

from yomi_optional_readings import ARABIC_NUMERAL


# Some names in Sudachi can also denote quantities (三千年, 四十本, 三千里).
# Require the assigned reading to express both the place and the counter.
QUANTITY_SURFACE = re.compile(r"[一二三四五六七八九]([十百千])([年本里])")
PLACE_ENDINGS = {"十": ("ジュウ", "ジュッ", "ジッ"), "百": ("ヒャク", "ビャク", "ピャク", "ヒャッ", "ビャッ", "ピャッ"),
                 "千": ("セン", "ゼン")}
COUNTER_READINGS = {"年": ("ネン",), "本": ("ホン", "ボン", "ポン"), "里": ("リ",)}


def mixed_arabic_numeral(surface):
    return bool(ARABIC_NUMERAL.search(surface) and any(char.isalpha() for char in surface))


def quantity_readings(surface, reading):
    match = QUANTITY_SURFACE.fullmatch(surface)
    if match and reading:
        place, counter = match.groups()
        for suffix in COUNTER_READINGS[counter]:
            if reading.endswith(suffix) and (amount := reading[:-len(suffix)]).endswith(PLACE_ENDINGS[place]):
                return amount, suffix
    return None
