"""Reading-dependent rules for numeric units."""

import re

from yomi_optional_readings import ARABIC_NUMERAL


# Some names in Sudachi can also denote quantities (三千年, 四十本, 三千里).
# Require the assigned reading to express both the place and the counter.
QUANTITY_SURFACE = re.compile(r"[一二三四五六七八九]([十百千])([年本里])")
PLACE_ENDINGS = {"十": ("ジュウ", "ジュッ", "ジッ"), "百": ("ヒャク", "ビャク", "ピャク", "ヒャッ", "ビャッ", "ピャッ"),
                 "千": ("セン", "ゼン")}
COUNTER_READINGS = {"年": ("ネン",), "本": ("ホン", "ボン", "ポン"), "里": ("リ",)}

# Only complete, resolved readings of these exact units determine a boundary.
QUANTITY_PARTS = {
    "何時": (("ナン", "ジ"),),
    "何人": (("ナン", "ニン"),),
    "何分": (("ナン", "プン"),),
    "何本": (("ナン", "ボン"),),
    "何色": (("ナン", "ショク"),),
    "何回": (("ナン", "カイ"),),
    "何個": (("ナン", "コ"),),
    "何日": (("ナン", "ニチ"),),
    "一行": (("イチ", "ギョウ"),),
    "一幕": (("イチ", "マク"),),
    "一足": (("イッ", "ソク"),),
    "一日": (("イチ", "ニチ"),),
    "十分": (("ジュッ", "プン"), ("ジッ", "プン")),
    "万人": (("マン", "ニン"),),
}
LEXICAL_READINGS = {
    "何時": {"イツ", "ナンドキ"},
    "何人": {"ナニジン", "ナンピト", "ナニビト"},
    "何分": {"ナニブン"},
    "何本": {"ナニモト"},
    "何色": {"ナニイロ"},
    "一行": {"イッコウ", "ヒトクダリ"},
    "一幕": {"ヒトマク"},
    "一足": {"ヒトアシ"},
    "一日": {"ツイタチ", "イッピ"},
    "十分": {"ジュウブン"},
    "万人": {"バンニン", "バンジン"},
}

# Either boundary is plausible for the very same reading. Keep it local.
CONTEXTUAL_NUMBERS = {
    "第一": ("ダイ", "イチ"),
    "一番": ("イチ", "バン"),
    "一時": ("イチ", "ジ"),
    "一杯": ("イッ", "パイ"),
    "一本": ("イッ", "ポン"),
    "一円": ("イチ", "エン"),
}


def mixed_arabic_numeral(surface):
    return bool(ARABIC_NUMERAL.search(surface) and any(char.isalpha() for char in surface))


def local_numeric_boundary(surface, reading):
    """Do not infer a global preference from an edit to a numeric convention."""
    return ((surface, reading) == ("年代", "ネンダイ")
            or reading in LEXICAL_READINGS.get(surface, ())
            or any(reading == "".join(pair) for pair in QUANTITY_PARTS.get(surface, ()))
            or (surface in CONTEXTUAL_NUMBERS and reading == "".join(CONTEXTUAL_NUMBERS[surface])))


def lexical_number_reading(text, left, right):
    """Recognize a complete lexical reading before treating the second part as a counter."""
    if len(left["surface"]) != 1 or len(right["surface"]) != 1:
        return None
    accepted = LEXICAL_READINGS.get(left["surface"] + right["surface"])
    start, middle = left["span"]
    if (not accepted or middle != right["span"][0] or (start and text[start - 1:start].isnumeric())
            or any(u.get("method") != "api" or not u.get("reading") or u.get("review")
                   or u.get("name_evidence") or u.get("rendaku", {}).get("override_key") for u in (left, right))):
        return None
    kana = left["reading"] + right["reading"]
    return kana if kana in accepted else None


def quantity_readings(surface, reading, *, preceding=""):
    if (surface == "年代" and reading == "ネンダイ"
            and re.fullmatch(r"[0-9０-９〇零一二三四五六七八九十百千万億兆]", preceding)):
        return "ネン", "ダイ"
    for parts in QUANTITY_PARTS.get(surface, ()):
        if reading == "".join(parts):
            return parts
    match = QUANTITY_SURFACE.fullmatch(surface)
    if match and reading:
        place, counter = match.groups()
        for suffix in COUNTER_READINGS[counter]:
            if reading.endswith(suffix) and (amount := reading[:-len(suffix)]).endswith(PLACE_ENDINGS[place]):
                return amount, suffix
    return None
