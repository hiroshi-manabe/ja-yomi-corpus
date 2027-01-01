"""Project the selected BCCWJ readings onto visible ruby bases."""
import argparse
from collections import Counter
from functools import lru_cache
import gzip
from html import escape
import json
import os
from pathlib import Path
import re
import tempfile
import unicodedata

from bccwj_benchmark_alignment import KANJI, KANA
from sample_bccwj_benchmark import LABELS, PREVIEW_LOCATIONS
from yomi_lexicon import GENERATED, annotation_dictionary, corrected_reading, reviewed_entries
from yomi_kanji_variants import spelling_variants
from yomi_optional_readings import ARABIC_NUMERAL, DIGIT_RUN


# Exact source spellings and accepted readings checked in the 7,000-sentence draw.
REVIEWED_RUBY = {
    ("馬　単", "ウマタン"): ((0,1,"ウマ"), (2,3,"タン")),
    ("一、三塁", "イチサンルイ"): ((0,1,"イチ"), (2,4,"サンルイ")),
    ("Ａ子", "エーコ"): ((0,1,"エー"), (1,2,"コ")),
    ("鉄、銅製", "テツドウセイ"): ((0,1,"テツ"), (2,4,"ドウセイ")),
    ("幽☆遊☆", "ユウユウ"): ((0,1,"ユウ"), (2,3,"ユウ")),
    ("陸、海、空軍", "リクカイクウグン"): ((0,1,"リク"), (2,3,"カイ"), (4,6,"クウグン")),
    ("（株）", "カブシキガイシャ"): ((1,2,"カブシキガイシャ"),),
    ("（阪）神", "ハンシン"): ((1,2,"ハン"), (3,4,"シン")),
    ("「真」実", "シンジツ"): ((1,2,"シン"), (3,4,"ジツ")),
    ("「言」葉", "コトバ"): ((1,2,"コト"), (3,4,"バ")),
    ("亜○亜", "アジア"): ((0,3,"アジア"),),
}


def width_key(surface):
    """Fold width variants without replacing unrelated compatibility characters."""
    return unicodedata.normalize("NFC", "".join(
        unicodedata.normalize("NFKC", char) if "\uff00" <= char <= "\uffef" or char == "\u3000" else char
        for char in surface
    ))


REVIEWED_BY_WIDTH = {(width_key(surface), kana): spans
                     for (surface, kana), spans in REVIEWED_RUBY.items()}
REVIEWED_BY_WIDTH.update({(width_key(row["surface"]), row["reading"]): tuple(map(tuple, row["ruby"]))
                          for row in reviewed_entries() if "ruby" in row})
ALIGNMENT_FLAGS = {"no_alignment", "ambiguous_alignment"}
RUBY_DICTIONARY = GENERATED / "ruby.jsonl"
STRETCH = re.compile(r"[ーｰ〜～]+")
KANA_REPEAT_TWICE = re.compile(r"([ぁ-ゖァ-ヺｦ-ﾟー]+)×[2２]")
KILOGRAM_SIGN = "㎏"
COMPATIBILITY_SYMBOL_READINGS = {
    "㎜": "ミリ",
    "㎝": "センチ",
    "㎞": "キロメートル",
    "㎡": "ヘイホウメートル",
    "㎥": "リッポウメートル",
    "㏄": "シーシー",
    "ℓ": "リットル",
    "℃": "ド",
    "℉": "カシド",
    "№": "ナンバー",
    "㈱": "カブ", "㊑": "カブ",
    "㈲": "ユウ", "㊒": "ユウ",
    "㈳": "シャ", "㊓": "シャ",
    "㈶": "ザイ", "㊖": "ザイ",
    "㈿": "キョウ", "㈻": "ガク", "㈹": "ダイ", "㈾": "シ",
    "㍿": "カブシキガイシャ",
    "㍾": "メイジ", "㍽": "タイショウ", "㍼": "ショウワ", "㍻": "ヘイセイ", "㋿": "レイワ",
    "〼": "マス",
}
STOCK_READINGS = (COMPATIBILITY_SYMBOL_READINGS["㈱"], COMPATIBILITY_SYMBOL_READINGS["㍿"])
# Match the original characters so mixed-width parentheses keep their offsets.
PARENTHESIZED_READINGS = {
    left + word + right: readings
    for word, readings in {
        "笑": ("ワライ",), "泣": ("ナキ",), "汗": ("アセ",), "涙": ("ナミダ",),
        "爆笑": ("バクショウ",), "苦笑": ("ニガワライ", "クショウ"),
        "株": STOCK_READINGS, "有": (COMPATIBILITY_SYMBOL_READINGS["㈲"],),
        "代": (COMPATIBILITY_SYMBOL_READINGS["㈹"],), "資": (COMPATIBILITY_SYMBOL_READINGS["㈾"],),
    }.items()
    for left in "(（" for right in ")）"
}
PARENTHESIZED_MARKER = re.compile("|".join(map(re.escape, PARENTHESIZED_READINGS)))
WEEKDAY_READINGS = dict(zip("月火水木金土日", ("ゲツ", "カ", "スイ", "モク", "キン", "ド", "ニチ"), strict=True))
WEEKDAY_SYMBOLS = {glyph: reading for glyphs in ("㈪㈫㈬㈭㈮㈯㈰", "㊊㊋㊌㊍㊎㊏㊐")
                   for glyph, reading in zip(glyphs, WEEKDAY_READINGS.values(), strict=True)}
RUBY_SYMBOLS = COMPATIBILITY_SYMBOL_READINGS.keys() | WEEKDAY_SYMBOLS.keys()
LATIN_LETTER_READINGS = dict(zip(
    "ABCDEFGHIJKLMNOPQRSTUVWXYZ",
    "エー ビー シー ディー イー エフ ジー エイチ アイ ジェー ケー エル エム エヌ オー "
    "ピー キュー アール エス ティー ユー ブイ ダブリュー エックス ワイ ゼット".split(),
    strict=True,
))


def inflected_review_readings(surface, lookup):
    if surface == "入って":
        return tuple(stem + "テ" for stem in lookup("入っ") if len(stem) > 1 and stem.endswith("ッ"))
    return ()


def add_review_reading_choices(unit, lookup):
    """Offer established readings that a lookup of the exact surface can miss."""
    surface = unit["surface"]
    if not unit.get("target", True):
        return False
    if surface == "通って":
        alternatives = (("トオッテ", "トオ"), ("カヨッテ", "カヨ"))
    elif surface in {"何", "何か"}:
        suffix = "カ" if surface == "何か" else ""
        alternatives = tuple((stem + suffix, stem) for stem in ("ナニ", "ナン"))
    elif surface in {"㈱", "㊑"}:
        alternatives = tuple((kana, kana) for kana in STOCK_READINGS)
    elif inflected := inflected_review_readings(surface, lookup):
        alternatives = tuple((reading, reading[:-2]) for reading in inflected)
    elif (len(surface) == 1 and (letter := width_key(surface)).isascii()
          and (reading := LATIN_LETTER_READINGS.get(letter.upper()))):
        alternatives = ((reading, reading),)
        if letter == "w":
            alternatives += (("ワット", "ワット"),)
    else:
        return False
    return add_distinct_reading_choices(unit, (dict(reading=reading, ruby=[[0, 1, ruby]])
                                               for reading, ruby in alternatives))


def add_distinct_reading_choices(unit, alternatives):
    choices = unit.setdefault("choices", [])
    known = {choice["reading"] for choice in choices}
    added = []
    for choice in alternatives:
        if choice["reading"] not in known:
            added.append(choice)
            known.add(choice["reading"])
    omission = next((i for i, choice in enumerate(choices) if choice["reading"] is None), len(choices))
    choices[omission:omission] = added
    return bool(added)


def reviewed_alignment(surface, reading):
    key = width_key(surface)
    return REVIEWED_BY_WIDTH.get((key, reading)) if len(key) == len(surface) else None


def modern_reading(kana):
    """Fold historical kana in katakana readings only. Source offsets and spellings stay literal."""
    return kana.replace("ヰ", "イ").replace("ヱ", "エ")


def katakana(value):
    return modern_reading("".join(chr(ord(c)+96) if "ぁ" <= c <= "ゖ" else c
                                  for c in unicodedata.normalize("NFKC", value)))


def hiragana(value):
    return "".join(chr(ord(c)-96) if "ァ" <= c <= "ヶ" else c for c in value)


def latin(char):
    return bool(re.fullmatch(r"[A-Za-zⅠⅤⅩⅬⅭⅮⅯⅰⅴⅹⅼⅽⅾⅿ]", width_key(char)))


def greek(char):
    return char.isalpha() and "GREEK" in unicodedata.name(char, "")


def pieces(surface):
    if DIGIT_RUN.fullmatch(surface):
        return [("base", 0, len(surface), surface)]
    if ARABIC_NUMERAL.fullmatch(surface):
        return None
    if any(map(latin, surface)) and re.fullmatch(
            r"[A-Za-z0-9.?!&'’‐‑-]+", width_key(surface)):
        return [("latin_base", 0, len(surface), surface)]
    kinds = []
    numeral_positions = {i for match in ARABIC_NUMERAL.finditer(surface) for i in range(*match.span())}
    for i, c in enumerate(surface):
        if c in "ﾞﾟ\u3099\u309a" and kinds and kinds[-1] == "anchor":
            kinds.append("anchor")
        elif (c in "@＠" and len(surface) > 1) or c in RUBY_SYMBOLS or c == KILOGRAM_SIGN or latin(c) or greek(c):
            kinds.append("latin_base")
        elif KANJI.fullmatch(c) or i in numeral_positions:
            kinds.append("base")
        elif KANA.fullmatch(katakana(c)) or c in "〜～":
            kinds.append("anchor")
        else:
            return None
    result = []
    start = 0
    while start < len(kinds):
        end = start+1
        while end < len(kinds) and kinds[end] == kinds[start]:
            # Keep the source offset of a possible counter ケ even inside a kana run.
            if surface[start] in "ケヶ" or surface[end] in "ケヶ":
                break
            end += 1
        result.append((kinds[start], start, end, surface[start:end]))
        start = end
    return result


KANA_ANCHOR_ALTERNATIVES = {"ケ": "[ケヶガカ]", "ヶ": "[ケヶガカ]", "ヵ": "[ヵカ]", "ッ": "[ッツ]"}


@lru_cache(maxsize=32768)
def kana_anchor_pattern(visible):
    spellings = dict.fromkeys((katakana(visible), katakana(STRETCH.sub("ー", visible))))
    patterns = ["".join(KANA_ANCHOR_ALTERNATIVES.get(c, re.escape(c)) for c in spelling)
                for spelling in spellings]
    return re.compile(patterns[0] if len(patterns) == 1 else "(?:" + "|".join(patterns) + ")")


@lru_cache(maxsize=32768)
def alignments(surface, kana):
    """Enumerate kana-anchor placements, with every ruby base owning nonempty kana."""
    kana = katakana(kana)
    if reviewed := reviewed_alignment(surface, kana):
        return (reviewed,)
    if not KANA.fullmatch(kana):
        return ()
    if surface in PARENTHESIZED_READINGS:
        return (((1, len(surface) - 1, kana),),)
    if (repeat := KANA_REPEAT_TWICE.fullmatch(surface)) and kana == katakana(repeat[1]) * 2:
        return (((repeat.end(1), len(surface), katakana(repeat[1])),),)
    if not KANA.search(katakana(surface)) and not ARABIC_NUMERAL.fullmatch(surface) and (
            KANJI.search(surface) or any(
                latin(c) or greek(c) or c == KILOGRAM_SIGN or c in RUBY_SYMBOLS
                for c in surface)):
        return (((0, len(surface), kana),),)
    groups = pieces(surface)
    if not groups:
        return ()
    found = []

    def visit(group, position, bases):
        if len(found) > 64:
            return
        if group == len(groups):
            if position == len(kana):
                found.append(tuple(bases))
            return
        kind, a, b, value = groups[group]
        if kind == "anchor":
            # Only a literal ケ or ヶ read as コ needs its own ruby. In particular,
            # do not treat hiragana け as a counter after katakana normalization.
            if value in ("ケ", "ヶ") and kana.startswith("コ", position):
                visit(group+1, position+1, bases+[(a, b, "コ")])
                return
            match = kana_anchor_pattern(value).match(kana, position)
            if match:
                visit(group+1, match.end(), bases)
            return
        endpoints = (len(kana),) if group == len(groups)-1 else range(position+1, len(kana)+1)
        for stop in endpoints:
            if stop > position:
                visit(group+1, stop, bases+[(a,b,kana[position:stop])])
    visit(0, 0, [])
    return tuple(found) if len(found) <= 64 else ()


def dictionary_readings(surface, lexicon):
    # The raw symbol entries for (株), (有) and (代) can return キゴウ.
    if surface in PARENTHESIZED_READINGS:
        return PARENTHESIZED_READINGS[surface]
    readings = {corrected_reading(surface, corrected_reading(key, katakana(entry.reading_form())))
                for key in {surface, *spelling_variants(width_key(surface))} for entry in lexicon.lookup(key)}
    return tuple(sorted(reading for reading in readings if KANA.fullmatch(reading)))


def collect_dictionary_evidence(surfaces, lexicon):
    surfaces = set(surfaces)
    evidence = saved_ruby_evidence(ruby_dictionary_version()).copy()
    observed = set()
    # Look up the bases themselves even if they occur only inside a mixed unit.
    bases = {part for surface in surfaces if KANA.search(katakana(surface))
             for kind, _, _, part in pieces(surface) or () if kind != "anchor"}
    for surface in sorted(surfaces | bases):
        key = width_key(surface)
        for reading in dictionary_readings(surface, lexicon):
            choices = alignments(surface, reading)
            if len(choices) == 1 and (key, reading) not in observed:
                observed.add((key, reading))
                for a,b,kana in choices[0]:
                    evidence[width_key(surface[a:b]),kana] += 1
    return evidence


@lru_cache(maxsize=4)
def read_ruby_dictionary(path, version):
    with path.open(encoding="utf-8") as stream:
        return {(row["surface"], row["reading"]): tuple(map(tuple, row["ruby"]))
                for line in stream if (row := json.loads(line))["status"] in {"unique", "reviewed", "visually_reviewed"}}


def ruby_dictionary_version(path=RUBY_DICTIONARY):
    return path.stat().st_mtime_ns if path.is_file() else None


def load_ruby_dictionary(path=RUBY_DICTIONARY):
    version = ruby_dictionary_version(path)
    return read_ruby_dictionary(path, version) if version is not None else {}


@lru_cache(maxsize=1)
def saved_ruby_evidence(version):
    entries = read_ruby_dictionary(RUBY_DICTIONARY, version) if version is not None else {}
    observed = {(width_key(surface), reading, width_key(surface[a:b]), kana)
                for (surface, reading), spans in entries.items() for a, b, kana in spans}
    return Counter((base, kana) for _, _, base, kana in observed)


def project(surface, kana, evidence, *, ruby_dictionary=None):
    kana = katakana(kana)
    if reviewed := reviewed_alignment(surface, kana):
        return "visually_reviewed", reviewed
    choices = alignments(surface, kana)
    if len(choices) == 1:
        return "unique", choices[0]
    if not choices:
        return "no_alignment", ()
    if ruby_dictionary is None:
        ruby_dictionary = load_ruby_dictionary()
    if ruby_dictionary.get((surface, kana)) in choices:
        return "dictionary_exact", ruby_dictionary[surface, kana]
    def score(option):
        product = 1
        for a,b,k in option:
            product *= 1 + 100*evidence.get((width_key(surface[a:b]), k), 0)
        return product
    ranked = sorted(choices, key=score, reverse=True)
    if score(ranked[0]) > score(ranked[1]):
        return "dictionary_ranked", ranked[0]
    return "ambiguous_alignment", ()


CALENDAR_VARIANTS = {
    "一昨日": ("オトトイ", "イッサクジツ"),
    "明後日": ("アサッテ", "ミョウゴニチ"),
    "明日": ("アシタ", "アス"),
}
CALENDAR_SPEECH = {("PM41_00343", 7880), ("PB42_00003", 4620)}


def apply_calendar_readings(record):
    text = record["text"]
    units = record["b_units"]
    active = record["active_readings"]
    for match in re.finditer("一昨日|明後日|明日", text):
        a, b = match.span()
        form = match[0]
        affected = [item for item in active if item["span"][0] < b and a < item["span"][1]]
        locations = [i for i,(l,r,_) in enumerate(units) if l < b and a < r]
        if not affected or not locations:
            continue
        first, last = locations[0], locations[-1]
        if (affected[0]["span"][0] != a or affected[-1]["span"][1] != b
                or units[first][0] != a or units[last][1] != b):
            continue
        original = "".join(item["reading"] or "" for item in affected)
        variants = CALENDAR_VARIANTS[form]
        if original not in variants:
            continue
        informal = record["register"] in {"OC", "OY"} or (
            record["sample"], record["original_start"]) in CALENDAR_SPEECH
        preferred = variants[0] if informal else original
        entry = {
            "span": [a,b], "reading": preferred, "review": False,
            "accepted_reading_alternatives": [value for value in variants if value != preferred],
            "source_spans": sorted({index for item in affected for index in item["source_spans"]}),
            "adjudication": "calendar_context",
        }
        if preferred != original:
            entry["reading_before_calendar_review"] = original
        if first != last:
            entry["units_before_calendar_review"] = units[first:last+1]
            units = units[:first]+[[a,b,form]]+units[last+1:]
        active = sorted([item for item in active if item not in affected]+[entry],
                        key=lambda item:item["span"])
    record["active_readings"] = active
    record["b_units"] = units


# Adjudicated occurrences in the benchmark. Offsets identify the exact source form.
CONTEXT_READINGS = {
    ("OC04_00900", 2350): [(34, "会社", "ガイシャ", "カイシャ")],
    ("OC01_00006", 2460): [(28, "方", "カタ", "ホウ")],
    ("PM31_00101", 74230): [(6, "正男", "ショウナン", "ジョンナム")],
    ("PN4c_00018", 6070): [(3, "日本", "ニッポン", "ニホン")],
    ("PN5a_00007", 5920): [(8, "日本", "ニッポン", "ニホン")],
    ("OW6X_00009", 14030): [
        (45, "日本", "ニッポン", "ニホン"), (112, "日本", "ニッポン", "ニホン"),
        (151, "日本", "ニッポン", "ニホン"),
    ],
    ("PN3d_00021", 11680): [(20, "二十四日", "ニチ", "ニジュウヨッカ")],
    ("PN4f_00008", 10620): [(19, "二十四日", "ニチ", "ニジュウヨッカ")],
    ("PM13_00014", 8230): [(13, "十四日", "ニチ", "ジュウヨッカ")],
    ("PB57_00012", 20610): [(32, "二四日", "ニチ", "ニジュウヨッカ")],
    ("PN3c_00005", 15000): [(22, "十四日", "ニチ", "ジュウヨッカ")],
    ("PN1e_00011", 430): [(50, "二十四日", "ニチ", "ニジュウヨッカ")],
    ("PB57_00012", 21520): [(48, "二四日", "ニチ", "ニジュウヨッカ")],
    ("PN3c_00008", 1180): [(0, "二十四日", "ニチ", "ニジュウヨッカ")],
    ("PN4c_00015", 4380): [(4, "十四日", "ニチ", "ジュウヨッカ")],
}


def apply_context_readings(record):
    key = (record["sample"], record["original_start"])
    if key not in CONTEXT_READINGS:
        return
    text = record["text"]
    units = record["b_units"]
    active = record["active_readings"]
    for a, form, expected, preferred in CONTEXT_READINGS[key]:
        b = a+len(form)
        affected = [x for x in active if x["span"][0] < b and a < x["span"][1]]
        locations = [i for i,(l,r,_) in enumerate(units) if l < b and a < r]
        if (text[a:b] != form or not affected or not locations
                or affected[0]["span"][0] != a or affected[-1]["span"][1] != b
                or "".join(x["reading"] or "" for x in affected) != expected):
            raise ValueError(f"Reviewed reading source changed at {key}, offset {a}")
        first, last = locations[0], locations[-1]
        if first != last and (units[first][0] != a or units[last][1] != b):
            raise ValueError(f"Reviewed reading cuts across a source unit at {key}, offset {a}")
        entry = {"span": [a,b], "reading": preferred, "review": False,
                 "adjudication": "context_reading_audit",
                 "source_spans": sorted({i for item in affected for i in item["source_spans"]}),
                 "readings_before_context_review": [item["reading"] for item in affected]}
        if first != last:
            entry["units_before_context_review"] = units[first:last+1]
            units = units[:first]+[[a,b,form]]+units[last+1:]
        active = sorted([item for item in active if item not in affected]+[entry],
                        key=lambda item:item["span"])
        record["unannotated_kanji_numerals"] = [span for span in record["unannotated_kanji_numerals"]
                                               if not (a <= span[0] < span[1] <= b)]
    record["active_readings"] = active
    record["b_units"] = units


def render(text, ruby):
    result = []
    pos = 0
    for item in ruby:
        a,b = item["span"]
        result.append(escape(text[pos:a]))
        result.append(f"<ruby>{escape(text[a:b])}<rp>（</rp><rt>{escape(hiragana(item['reading']))}</rt><rp>）</rp></ruby>")
        pos = b
    result.append(escape(text[pos:]))
    return "".join(result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input",type=Path)
    parser.add_argument("output",type=Path)
    args = parser.parse_args()
    with gzip.open(args.input,"rt",encoding="utf-8") as stream:
        records = [json.loads(line) for line in stream]
    for r in records:
        apply_calendar_readings(r)
        apply_context_readings(r)
    surfaces = {r["text"][slice(*x["span"])] for r in records for x in r["active_readings"]
                if x["reading"] and (KANJI.search(r["text"][slice(*x["span"])])
                                     or any(map(latin, r["text"][slice(*x["span"])])))}
    evidence = collect_dictionary_evidence(surfaces, annotation_dictionary())
    ruby_dictionary = load_ruby_dictionary()
    counts = Counter()
    examples = {}
    review = []
    for r in records:
        text = r["text"]
        ruby = []
        pending = []
        for x in r["active_readings"]:
            a,b = x["span"]
            surface = text[a:b]
            counts["context_reading_corrections"] += x.get("adjudication") == "context_reading_audit"
            if x["reading"]:
                original = katakana(x["reading"])
                x["reading"] = corrected_reading(surface, original)
                if x["reading"] != original:
                    x["source_reading_before_kana_correction"] = original
                    counts["visible_kana_corrections"] += 1
            if surface == "物ほしみ" and x["reading"] == "モノオシミ":
                x["source_reading_before_kana_correction"] = x["reading"]
                x["reading"] = "モノホシミ"
                counts["visible_kana_corrections"] += 1
            if not x["reading"] or x.get("adjudication") == "kaomoji":
                continue
            if not (KANJI.search(surface) or any(map(latin, surface)) or re.fullmatch(r"[0-9０-９]+つ",surface)):
                continue
            if not KANJI.search(surface) and any(map(latin, surface)) and not KANA.fullmatch(x["reading"]):
                continue
            status, aligned = project(surface, x["reading"], evidence, ruby_dictionary=ruby_dictionary)
            counts[status] += 1
            if not aligned:
                pending.append({"span": [a,b], "status": status})
                review.append((r["register"],surface,x["reading"],status))
            for left,right,reading in aligned:
                ruby.append({"span": [a+left,a+right], "reading": reading,
                             "alignment": status})
        r["ruby_spans"] = ruby
        r["ruby_review"] = pending
        counts["sentences_with_review"] += bool(pending)
        for sample_surface in ("Ａ子", "物ほしみ", "一昨日", "明後日"):
            if sample_surface not in examples and (start := text.find(sample_surface)) >= 0:
                finish = start+len(sample_surface)
                spans = [{**span, "span": [span["span"][0]-start,span["span"][1]-start]}
                         for span in ruby if start <= span["span"][0] < span["span"][1] <= finish]
                if spans:
                    examples[sample_surface] = render(sample_surface,spans)
        key = (r["sample"],r["original_start"])
        if key in PREVIEW_LOCATIONS.values():
            examples[r["register"]] = render(text,ruby)
        if "未だ" in text and "未だ" not in examples and any(
                text[slice(*span["span"])] == "未" and span["reading"] == "イマ" for span in ruby):
            examples["未だ"] = render(text,ruby)
    counts["sentences"] = len(records)
    with tempfile.TemporaryDirectory(dir=args.output) as scratch:
        folder=Path(scratch)
        names=("bccwj-7000-ruby.jsonl.gz","bccwj-ruby-preview.html","bccwj-ruby-summary.json")
        with gzip.open(folder/names[0],"wt",encoding="utf-8",compresslevel=3) as out:
            for r in records:
                print(json.dumps(r,ensure_ascii=False,separators=(",",":")),file=out)
        doc = ['<!doctype html><meta charset="utf-8"><html lang="ja"><title>BCCWJ ruby preview</title>',
               '<style>body{max-width:55rem;margin:3rem auto;padding:0 1rem;font-family:system-ui;line-height:2}rt{font-size:.62em}p{white-space:pre-wrap}</style>',
               '<h1>BCCWJ ruby preview</h1>']
        for label,text in examples.items():
            doc.append(f'<h2>{escape(LABELS.get(label,label))}</h2><p>{text}</p>')
        doc.append('<h2>Examples awaiting review</h2><ul>')
        for register,surface,kana,status in review[:20]:
            doc.append(f'<li>{escape(register)} · {escape(surface)} · {escape(kana)} · {escape(status)}</li>')
        doc.append('</ul>')
        (folder/names[1]).write_text("\n".join(doc),encoding="utf-8")
        (folder/names[2]).write_text(json.dumps(dict(counts),indent=2)+"\n",encoding="utf-8")
        for name in names:
            if (args.output/name).exists():
                raise FileExistsError(name)
        for name in names:
            (folder/name).chmod(0o600)
            os.link(folder/name,args.output/name)
    print(json.dumps(dict(counts),indent=2))


if __name__ == "__main__":
    main()
