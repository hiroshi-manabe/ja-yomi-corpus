"""Reading-dependent rules for numeric units."""

from itertools import pairwise
import re

from bccwj_full_b import DAY_READINGS, EXCEPTIONS
from yomi_optional_readings import ARABIC_NUMERAL


# Some names in Sudachi can also denote quantities (三千年, 四十本, 三千里).
# Require the assigned reading to express both the place and the counter.
QUANTITY_SURFACE = re.compile(r"[一二三四五六七八九]([十百千])([年本里])")
PLACE_ENDINGS = {"十": ("ジュウ", "ジュッ", "ジッ"), "百": ("ヒャク", "ビャク", "ピャク", "ヒャッ", "ビャッ", "ピャッ"),
                 "千": ("セン", "ゼン")}
COUNTER_READINGS = {"年": ("ネン",), "本": ("ホン", "ボン", "ポン"), "里": ("リ",)}

# These layouts are local to a preceding numeral. Keep standalone nouns intact.
COUNTER_SUFFIX_PARTS = {
    "回戦": (("カイ", "セン"),),
    "年代": (("ネン", "ダイ"),),
    "番手": (("バン", "テ"),),
    "番目": (("バン", "メ"),),
    "度目": (("ド", "メ"),),
    "代目": (("ダイ", "メ"),),
    "時半": (("ジ", "ハン"),),
    "分間": (("フン", "カン"), ("プン", "カン")),
    "歳児": (("サイ", "ジ"),),
    "歳差": (("サイ", "サ"),),
    "人組": (("ニン", "グミ"),),
    "期生": (("キ", "セイ"),),
    "号線": (("ゴウ", "セン"),),
    "号館": (("ゴウ", "カン"),),
    "号機": (("ゴウ", "キ"),),
    "年版": (("ネン", "バン"),),
    "年間": (("ネン", "カン"),),
}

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
KANJI_NUMBERS = dict(enumerate("一二三四五六七八九十", 1)) | {14: "十四", 20: "二十", 24: "二十四"}
NATIVE_COUNTS = {KANJI_NUMBERS[n] + "つ": EXCEPTIONS[f"{n}つ"] for n in range(1, 10)}
LEXICAL_READINGS = {
    "何時": {"イツ", "ナンドキ"},
    "何人": {"ナニジン", "ナンピト", "ナニビト"},
    "何分": {"ナニブン"},
    "何本": {"ナニモト"},
    "何色": {"ナニイロ"},
    "一行": {"イッコウ", "ヒトクダリ"},
    "一幕": {"ヒトマク"},
    "一足": {"ヒトアシ"},
    **{KANJI_NUMBERS[n] + "日": set(kana) - {"イチニチ"} for n, kana in DAY_READINGS.items()},
    **NATIVE_COUNTS,
    "十分": {"ジュウブン"},
    "万人": {"バンニン", "バンジン"},
}
LEXICAL_PREFIXES = {word[:i] for word in LEXICAL_READINGS for i in range(1, len(word))}

# Either boundary is plausible for the very same reading. Keep it local.
CONTEXTUAL_NUMBERS = {
    "一人前": ("イチ", "ニン", "マエ"),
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
    return ((surface, reading) in {("一人", "イチニン"), ("人前", "ニンマエ")}
            or any(reading == "".join(pair) for pair in COUNTER_SUFFIX_PARTS.get(surface, ()))
            or reading in LEXICAL_READINGS.get(surface, ())
            or any(reading == "".join(pair) for pair in QUANTITY_PARTS.get(surface, ()))
            or (surface in CONTEXTUAL_NUMBERS and reading == "".join(CONTEXTUAL_NUMBERS[surface])))


def lexical_number_reading(text, *parts):
    """Match complete readings even when the numeral itself spans several units."""
    accepted = LEXICAL_READINGS.get("".join(u["surface"] for u in parts))
    start = parts[0]["span"][0]
    if (not accepted or (start and text[start - 1:start].isnumeric())
            or any(a["span"][1] != b["span"][0] for a, b in pairwise(parts))
            or any(not u.get("reading") or u.get("review") or u.get("name_evidence")
                   or u.get("rendaku", {}).get("override_key")
                   or (u.get("method") != "api" and (u["surface"], u.get("method")) != ("つ", "visible_kana"))
                   for u in parts)):
        return None
    kana = "".join(u["reading"] for u in parts)
    return kana if kana in accepted else None


def lexical_number_join(row, index, searched):
    """Consume whole units up to the end of a known expression, e.g. 二十｜四｜日."""
    units = row["units"]
    surface = units[index]["surface"]
    stop = index + 1
    while surface in LEXICAL_PREFIXES and stop < len(units):
        surface += units[stop]["surface"]
        stop += 1
        if surface in LEXICAL_READINGS:
            parts = units[index:stop]
            if (reading := lexical_number_reading(row.get("text", ""), *parts)) and not any(
                    (row["number"], tuple(u["span"])) in searched for u in parts):
                return stop, surface, reading


def quantity_readings(surface, reading, *, preceding=""):
    if surface in COUNTER_SUFFIX_PARTS and re.fullmatch(r"[0-9０-９〇零一二三四五六七八九十百千万億兆]", preceding):
        return next((pair for pair in COUNTER_SUFFIX_PARTS[surface] if "".join(pair) == reading), None)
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
