"""Prepare Sudachi B units for reading annotation."""

from functools import cache, lru_cache
from importlib.metadata import version
from itertools import groupby, pairwise
from pathlib import Path
import re
from threading import local
import unicodedata

from bccwj_full_b import EXCEPTIONS, NUMBER_LIST_OR_RANGE, NUMERAL_FORMS, numeric_form_key
from bccwj_manual_cleanup import faces
from bccwj_ruby import (COMPATIBILITY_SYMBOL_READINGS, KANA, PARENTHESIZED_MARKER, PARENTHESIZED_READINGS,
                        STRETCH, WEEKDAY_READINGS, WEEKDAY_SYMBOLS, katakana, width_key)
from yomi_learned_boundaries import apply_learned_boundaries
from yomi_boundary_joins import apply_dictionary_joins, approved_boundary_joins, join_units
from yomi_optional_readings import ARABIC_NUMERAL, DIGIT_RUN, KANJI_DIGITS, laughter_spans

MERGE_RULE_VERSION = 10
ANNOTATION_POSTPROCESS_VERSION = 57
CAUSATIVE_AUXILIARIES = {"せる", "させる"}
MASK_SYMBOLS = frozenset("○〇◯●×✕✖")
POLITE_NEGATIVE_PAST = ("ませ", "ん", "でし", "た")
CONTRACTED_AUXILIARIES = {
    "てる", "でる", "てく", "でく", "とく", "どく",
    "ちゃう", "じゃう", "ちまう", "じまう", "とる", "どる",
}
DAY_DURATION = re.compile(r"[0-9０-９〇一二三四五六七八九十百千万]*日間")
NUMBER_CHARACTER = re.compile(r"[0-9０-９〇一二三四五六七八九十百千万]")
DIGIT_LIST_COMMA = re.compile(r"(?<=[0-9０-９])、(?=[0-9０-９])")
PERCENT_SIGNS = frozenset("%％")
ORDINAL_NEIGHBOR = re.compile(r"[A-Za-zＡ-Ｚａ-ｚ0-9０-９_＿]")
ELAPSED_DAYS = re.compile(r"経[っつちてたるれ過]")
LATIN_LETTER = re.compile(r"[A-Za-zＡ-Ｚａ-ｚ]")
KAOMOJI_POINTING_HAND = re.compile(r"(?<![A-Za-zＡ-Ｚａ-ｚ0-9０-９])[mｍ][9９]$")
KAOMOJI_SNEEZE = re.compile(r"[･・][：:]∴")
KAOMOJI_TEARS = re.compile(r"(?<=[ぁ-ゖァ-ヺ一-龯々ー])[;；]{2,}(?=[)）、。!?！？\s]|$)")
KAOMOJI_SYMBOL_FORMS = re.compile(
    rf"(?<!{ORDINAL_NEIGHBOR.pattern})(?:"
    r"[（(][oOｏＯ][_＿][ \t　]*[_＿][）)][oOｏＯ]"
    r"|[（(][_＿][ \t　]*[_＿][;；]?[）)]"
    r"|[_＿][（(][.．][_＿][.．][）)][_＿]"
    r"|[（(]°[_＿]°[）)]"
    r"|[（(][/／][_＿][<＜][。｡][）)]"
    r"|[（(][>＞][.．][）)]ヾ"
    r"|[（(][ \t　]+一一[）)]|[（(][＾^]{2}♪|[（(][＾^][-－][＾^]ゞ[）)]?)"
    rf"(?!{ORDINAL_NEIGHBOR.pattern})"
)
KAOMOJI_BRACKETS = re.compile(r"[（(]([^()（）\n]{1,128})[）)]")
KAOMOJI_TEARDROPS = re.compile(r"\u0325{2,}")
KAOMOJI_STANDALONE = re.compile(
    rf"(?<!{ORDINAL_NEIGHBOR.pattern})(?:"
    r"[＾^][ \t　]*[_＿.．–-][ \t　]*[＾^](?:ﾉｼ)?|[>＞][_＿][<＜]|≧[∀▽ｍmω]≦|[oOｏＯ][rRｒＲ][zZｚＺ])"
    rf"(?!{ORDINAL_NEIGHBOR.pattern})"
)
KAOMOJI_WAVING_BODY = re.compile(
    r"[ノ。○●*o〃,=´`@;]{0,3}(?:[・゚゜•˙'´`-][ωдД∀▽△◇ロзεΘェo][・゚゜•˙'´`-]"
    r"|[>≧][ω∀∇▽vVoдДε][<≦])[ノ。○●*o〃,=´`@;]{0,3}"
)
KAOMOJI_COMPACT_BODY = re.compile(
    r"(?:ρ_[-‐–・.、;；]|[-‐–・.、;；]_ρ"
    r"|≧[∀∇▽◇mω]≦|(?:-_-|=_=)[#;]?"
    r"|。?・ω・。?|([#*]?)[・·。°゚][_ωдД∀▽△◇ロo][・·。°゚]\1)"
)
# Symmetric eyes, optional cheek marks and a visible mouth or space.
KAOMOJI_V_EYES = re.compile(r"\*?v(?:[._。]|\s+)v[。*]?")
KAOMOJI_MOTION = re.compile(r"(?:ε[=＝≡]+){1,12}$")
KAOMOJI_BOX_ARMS = {"┏": "┛", "┌": "┘"}
KAOMOJI_RUNNING_BODY = re.compile(r"[-・·。°゚´`><^;:,、_ωдД∀▽△◇ロ□*+≧≦!'\"~]{3,24}")
KAOMOJI_LEFT_GESTURE = re.compile(r"[ヽヾΣσ┌٩]$")
KAOMOJI_RIGHT_GESTURE = re.compile(
    rf"(?:[/／]{{1,2}}[~～]{{0,3}}|[vVｖＶbｂ][☆★]?)(?!{ORDINAL_NEIGHBOR.pattern})"
    r"|[ノﾉ][ﾞ゛\u3099ﾟ゜\u309a]|[ヽヾゞ┘و][☆★]?|(?:ﾉｼ|ノヽ|[ノﾉ丿])[☆★]?(?![ァ-ヺーｦ-ﾟ])|[☆★]"
)
# Keep plain sentence punctuation outside. A sparkle trail needs a decorative
# mark and a dot or ring, as in ﾉﾞ*。 or ﾉﾟ.+:｡.
KAOMOJI_SPARKLES = re.compile(r"(?:[ノﾉ丿ヾゞヽ][ﾞ゛\u3099]?)?([ﾟ゜\u309a*＊。｡.．+＋:：･・☆★]{2,16})")
KAOMOJI_SPARKLE_PREFIX = re.compile(r"[.．][*＊][･・][ﾟ゜\u309a]$")
# Exact faces observed in the corpus audit, with spaces and width variants folded.
KAOMOJI_LITERAL_BODIES = frozenset("".join(width_key(face).split()) for face in r"""ω-、
｡ゝｪ･b
¯∀¯;
0ﾟ`･ω･´｡0
∩´∀｀
´°̥ω°̥｀
⋈◍＞◡＜◍
◍•ᴗ•◍
ˊ̱˂˃ˋ̱
〃ω〃
ˊᵕˋ;
*´罒`*
ﾉД`
-.-
‘ω’
*ΦωΦ
•‿•
//∇//
இдஇ;
/ω＼
о´∀`о
"⌒∇⌒"
/∀\
｡・д・｡
･･;
~_~;
+_+
ゝω・
●д●
●∀●
ノﾟДﾟ
ﾟДﾟ
‘Д’
嬉´∀｀嬉
ˊo̴̶̷̤⌄o̴̶̷̤ˋ
ﾟ∀ﾟ;
*≧∀≦
||ﾟДﾟ
｀･ω･
;・ω・
^0^
ﾟдﾟlll
=ﾟωﾟ
・△・;
´▽`
*≧▽≦
pﾟ∀ﾟq
*≧ｍ≦
ｷΦдΦ
┐「ε:
｡-ω-
=´▽`=
ΦωΦ
^.-
ρ＿；
✧д✧
ˊᗜˋ*
ﾟ∀ﾟゞ
。-`ω-
ﾟдﾟ
；・∀・
｡-_-｡
ﾟдﾟ;
≧∀≦
⌒-⌒
≧ｍ≦
・Θ・;
ﾟ∀ﾟﾉ
ㅅ´˘`
ﾉД`;
＠_＠;
'ω'
*- -""".splitlines())


DIGIT_LATIN_WORD = re.compile(r"[0-9０-９]+[A-Za-zＡ-Ｚａ-ｚ][0-9０-９A-Za-zＡ-Ｚａ-ｚ]*")
DESIGNATION_NEIGHBORS = "A-Za-zＡ-Ｚａ-ｚ0-9０-９_＿@＠/／&＆'’"
DESIGNATION_HYPHENS = "－‐‑–-"
SHORT_DESIGNATION = re.compile(
    rf"(?<![{DESIGNATION_NEIGHBORS}.．{DESIGNATION_HYPHENS}])"
    rf"[A-ZＡ-Ｚ][{DESIGNATION_HYPHENS}]?[0-9０-９]{{1,3}}"
    rf"(?![{DESIGNATION_NEIGHBORS}{DESIGNATION_HYPHENS}]|[.．][{DESIGNATION_NEIGHBORS}])"
)
DESIGNATION_PART = r"[A-Za-zＡ-Ｚａ-ｚ0-9０-９]+"
HYPHENATED_DESIGNATION = re.compile(
    rf"(?<![{DESIGNATION_NEIGHBORS}.．{DESIGNATION_HYPHENS}])"
    rf"(?:℃|°[CcＣｃ]|(?=[0-9０-９{DESIGNATION_HYPHENS}]*[A-Za-zＡ-Ｚａ-ｚ]){DESIGNATION_PART})"
    rf"(?:[{DESIGNATION_HYPHENS}]{DESIGNATION_PART})+"
    rf"(?![{DESIGNATION_NEIGHBORS}{DESIGNATION_HYPHENS}]|[.．][{DESIGNATION_NEIGHBORS}])"
)
HYPHENATED_FALLBACKS = {
    "k-pop": "ケーポップ", "j-pop": "ジェーポップ", "g-shock": "ジーショック",
}
GRAND_PRIX_READINGS = {"m-1": "エムワン", "r-1": "アールワン", "k-1": "ケイワン"}
HYPHEN_TRANSLATION = str.maketrans("‐‑–", "---")
GRAND_PRIX_SUFFIX = re.compile(r"[ \t　]*(?:グランプリ|ぐらんぷり)")
FORMULA_ONE_SUFFIX = re.compile(r"\s*(?:の\s*)?(?:(?:日本|モナコ|フランス|イギリス)?(?:グランプリ|ＧＰ|GP)|"
                                r"世界選手権|レース|ドライバー|マシン|サーキット)")
FORMULA_ONE_CONTEXT = re.compile(r"フォーミュラ[・ 　]?(?:ワン|[1１])|自動車レース|モータースポーツ")
NON_RACING_F1_SUFFIX = re.compile(r"\s*(?:キー|ボタン|セル|機能キー|カメラ|レンズ)")
KATAKANA_LETTER = re.compile(r"[ァ-ヺヽヾーｦ-ﾟ]")
LEXICAL_NOUNS = {("名詞", "普通名詞"), ("名詞", "固有名詞")}
ANNOTATION_DELIMITERS = frozenset('()（）[]［］{}｛｝〔〕〈〉《》「」『』【】〖〗〘〙〚〛｢｣"“”')
CONNECTIVES = re.compile(
    r"ので(?![はも]|あれば|あろう|(?:ある|あった)(?=[、。！？]|$))"
    r"|にもかかわらず(?!に)"
)
INITIAL_DEWA = re.compile(r'^[\s「『（(【〈《“"｢]*(?P<connective>(?:では)+)')
DEWA_PREDICATES = {"ない", "無い", "ある", "有る", "在る", "ござる", "御座る"}
DEWA_NEGATIVE_ENDINGS = re.compile(r"\s*(?:いけ(?:な|ませ)|ならな|なりませ)")
HITORI = ("一人", "1人", "１人", "ひとり", "ヒトリ", "ﾋﾄﾘ", "独り", "壱人", "壹人")
HITORI_PAIR = re.compile(r"(?:" + "|".join(HITORI) + r"){2}")
FIXED_EXPRESSION_READINGS = {
    "皆様": "ミナサマ", "皆さま": "ミナサマ", "みな様": "ミナサマ", "みなさま": "ミナサマ",
    "皆さん": "ミナサン", "みなさん": "ミナサン",
    "神様": "カミサマ", "神さま": "カミサマ", "かみさま": "カミサマ",
    "おじいちゃん": "オジイチャン", "お爺ちゃん": "オジイチャン", "お祖父ちゃん": "オジイチャン",
    "おばあちゃん": "オバアチャン", "お婆ちゃん": "オバアチャン", "お祖母ちゃん": "オバアチャン",
    "おじいさん": "オジイサン", "お爺さん": "オジイサン", "お祖父さん": "オジイサン",
    "おばあさん": "オバアサン", "お婆さん": "オバアサン", "お祖母さん": "オバアサン",
    "おじいさま": "オジイサマ", "おじい様": "オジイサマ", "お爺様": "オジイサマ",
    "おばあさま": "オバアサマ", "おばあ様": "オバアサマ", "お婆様": "オバアサマ",
    "じいちゃん": "ジイチャン", "爺ちゃん": "ジイチャン", "ばあちゃん": "バアチャン", "婆ちゃん": "バアチャン",
    "じいさん": "ジイサン", "爺さん": "ジイサン", "ばあさん": "バアサン", "婆さん": "バアサン",
    "じいじ": "ジイジ", "ばあば": "バアバ",
    "お母ちゃん": "オカアチャン", "おかあちゃん": "オカアチャン",
    "お父ちゃん": "オトウチャン", "おとうちゃん": "オトウチャン",
    "おじさん": "オジサン", "おばさん": "オバサン",
    "おじちゃん": "オジチャン", "おばちゃん": "オバチャン",
    "お土産": "オミヤゲ", "おみやげ": "オミヤゲ", "おもてなし": "オモテナシ",
    "ごちそうさま": "ゴチソウサマ", "ご馳走様": "ゴチソウサマ", "ご馳走さま": "ゴチソウサマ",
    "ご褒美": "ゴホウビ", "ごほうび": "ゴホウビ",
    "おまわりさん": "オマワリサン", "お巡りさん": "オマワリサン",
    "お坊さん": "オボウサン", "おぼうさん": "オボウサン",
    "お化け": "オバケ", "おばけ": "オバケ", "お雑煮": "オゾウニ", "おぞうに": "オゾウニ",
    "おばんざい": "オバンザイ", "おしるこ": "オシルコ", "お手玉": "オテダマ", "おはじき": "オハジキ",
    "そっくりさん": "ソックリサン",
}
FIXED_EXPRESSIONS = re.compile("|".join(map(re.escape, FIXED_EXPRESSION_READINGS)))
FIXED_EXPRESSION_READINGS.update({a + b: "ヒトリヒトリ" for a in HITORI for b in HITORI})
ELONGATED_GREETINGS = re.compile(r"(?:ひさしぶり|ありがとう|おつかれ)" + STRETCH.pattern)
VARIATION_SELECTOR = r"[\ufe00-\ufe0f\U000e0100-\U000e01ef]"
VARIATION_SELECTORS = re.compile(fr"{VARIATION_SELECTOR}+")
KATAKANA_MIDDLE_DOT = re.compile(fr"(?<={KATAKANA_LETTER.pattern})[・･](?={KATAKANA_LETTER.pattern})")
MIDDLE_DOT_WORDS = frozenset(
    word for line in (Path(__file__).resolve().parents[1] / "lexicon" / "sudachi-middle-dot-words.txt")
    .read_text(encoding="utf-8").splitlines() if (word := line.strip()) and not word.startswith("#")
)
MIDDLE_DOT_WORD_LIMIT = 2 * max(map(len, MIDDLE_DOT_WORDS))
WEEKEND_DAY_LIST = re.compile(r"土[・･]日曜(?:日)?")
HUNDRED_YEN_SHOP = re.compile(r"(?<!\d)(?<!\d[.．,，])[1１][0０]{2}均(?![一等])")
PLAYSTATION_NEIGHBORS = DESIGNATION_NEIGHBORS.replace("/", "").replace("／", "")
PLAYSTATION = re.compile(rf"(?<![{PLAYSTATION_NEIGHBORS}])[PＰ][SＳ][2-5２-５](?![{PLAYSTATION_NEIGHBORS}])")
PLAYSTATION_READINGS = {
    "PS2": "ピーエスツー", "PS3": "ピーエススリー", "PS4": "ピーエスフォー", "PS5": "ピーエスファイブ",
}
DATE_BEFORE_WEEKDAY = (
    r"(?<![0-9０-９])(?:[0-9０-９]{1,2}日|(?:[0-9０-９]{2,4}[/／])?[0-9０-９]{1,2}[/／][0-9０-９]{1,2})"
    r"[ \t　]*"
)
DATE_WEEKDAY = re.compile(DATE_BEFORE_WEEKDAY + r"[（(][ \t　]*([月火水木金土日])[ \t　]*[)）]")
DATE_WEEKDAY_SYMBOL = re.compile(DATE_BEFORE_WEEKDAY + rf"([{''.join(WEEKDAY_SYMBOLS)}])")
FIXED_BOUNDARIES = re.compile(r"(?<=に)おける|ならでは|一昨日|一昨年|太平洋|日本海")
LIKING_INFLECTION = re.compile(r"入([っらりる][ぁ-ゖ]*)")
KANJI_SMALL_PLACES = "十拾百佰陌千仟阡"
KANJI_LARGE_PLACES = "万萬億兆"
KANJI_NUMERAL_UNITS = KANJI_SMALL_PLACES + KANJI_LARGE_PLACES
KANJI_FOUR_DIGITS = re.compile(fr"(?:[{KANJI_DIGITS}]{VARIATION_SELECTOR}*){{4}}")
KANJI_PLACE_PART = re.compile(
    fr"{KANJI_FOUR_DIGITS.pattern}|"
    fr"[{KANJI_DIGITS}]{VARIATION_SELECTOR}*(?:[{KANJI_SMALL_PLACES}]{VARIATION_SELECTOR}*)?"
    fr"|[{KANJI_NUMERAL_UNITS}]{VARIATION_SELECTOR}*"
)
# Within each four-digit section the places must occur in descending order.
KANJI_PLACE_SECTION = re.compile(
    fr"(?:[{KANJI_DIGITS}]?[千仟阡])?(?:[{KANJI_DIGITS}]?[百佰陌])?(?:[{KANJI_DIGITS}]?[十拾])?[{KANJI_DIGITS}]?"
)
# Sudachi also tags some place names as numbers. Leave their boundaries
# available for contextual repair, including names ending in ヶ + terrain.
PLACE_NAME_CONTEXT = re.compile(r"(?:四万|八万|九十九)(?=温泉|町|村|駅|地区|の|から)|"
                                r"[一二三四五六七八九十百千]+(?=ヶ[峠乢山岳谷島原丘崎浜沢])")
TSU_NUMERALS = frozenset("123456789１２３４５６７８９一二三四五六七八九壱弐参壹貳參")
TSU_NATIVE_READINGS = {"ヒト", "フタ", "ミッ", "ヨッ", "イツ", "ムッ", "ナナ", "ヤッ", "ココノ"}
_selection_thread = local()
KANJI_NUMERAL_SEQUENCE = re.compile(fr"(?:[{KANJI_DIGITS}{KANJI_NUMERAL_UNITS}]{VARIATION_SELECTOR}*)+")
SONG_ORDINAL = re.compile(
    fr"(?:何|[0-9０-９]+|[{KANJI_DIGITS}{KANJI_NUMERAL_UNITS}]+)(?P<counter>曲)目"
)
KANJI_DIGIT_CONTEXT_FORMS = {"一二三", "二八", "五七五", "七五三"}


def sudachi_b(*, reviewed=False):
    from sudachipy import Dictionary, SplitMode

    if reviewed:
        from yomi_lexicon import annotation_dictionary

        tokenizer = annotation_dictionary().create()
    else:
        tokenizer = Dictionary(dict="core").create()
    return lambda text: tokenizer.tokenize(text, SplitMode.B)


def selection_sudachi_b(text):
    if not hasattr(_selection_thread, "tokenize"):
        _selection_thread.tokenize = sudachi_b(reviewed=True)
    return _selection_thread.tokenize(text)


def sudachi_b_entries(*, include_a=False):
    """Return POS and kana, optionally with the registered A units, for B entries."""
    from sudachipy import Dictionary, SplitMode
    from bccwj_ruby import width_key

    dictionary = Dictionary(dict="core")

    def describe(entry):
        basic = (entry.part_of_speech(), entry.reading_form())
        if not include_a:
            return basic
        return (*basic, tuple((width_key(part.surface()), part.part_of_speech())
                              for part in entry.split(SplitMode.A)))

    @lru_cache(maxsize=131072)
    def entries(surface):
        return tuple(sorted({describe(entry)
                             for key in {surface, width_key(surface)} for entry in dictionary.lookup(key)
                             if not entry.split(SplitMode.B)}))

    return entries


def sudachi_b_tags():
    lookup = sudachi_b_entries()

    @lru_cache(maxsize=131072)
    def tags(surface):
        return tuple(sorted({pos for pos, _ in lookup(surface)}))

    return tags


def guarded_dictionary_span(text, start, end, tags):
    if not any(tag[:2] in LEXICAL_NOUNS for tag in tags):
        return False
    if any(char.isdecimal() for char in text[start:end]):
        return False
    if start and text[start] in "年月日時分秒週" and NUMBER_CHARACTER.fullmatch(text[start - 1]):
        return False
    for pattern in (LATIN_LETTER, KATAKANA_LETTER):
        if start and pattern.fullmatch(text[start - 1]) and pattern.fullmatch(text[start]):
            return False
        if end < len(text) and pattern.fullmatch(text[end - 1]) and pattern.fullmatch(text[end]):
            return False
    return True


def sudachi_b_lexicon():
    lookup = sudachi_b_entries()
    return lambda surface: bool(lookup(surface))


def sudachi_versions():
    return {name: version(name) for name in ("SudachiPy", "SudachiDict-core")}


def checked_units(text, units):
    """Validate [start, end, surface] records against the exact source."""
    result = []
    cursor = 0
    for start, end, surface in units:
        if start != cursor or not start < end <= len(text) or surface != text[start:end]:
            raise ValueError(f"Units do not cover the source at character {cursor}")
        result.append((start, end, surface))
        cursor = end
    if cursor != len(text):
        raise ValueError(f"Units end at {cursor}, but the source has {len(text)} characters")
    return result


def verb_ending(previous, current):
    if previous is None or current is None:
        return False
    conjugation = previous[5]
    continuative = conjugation.startswith("連用形")
    adjective = previous[0] == "形容詞"
    if current[:2] == ("助詞", "副助詞") and current[6] in {"たり", "だり"}:
        return continuative and (not adjective or current[6] == "たり")
    if current[:2] == ("助詞", "接続助詞"):
        if current[6] == "ば":
            return conjugation.startswith("仮定形")
        if current[6] == "で":
            return not adjective and (continuative or
                                      (previous[4] == "助動詞-ナイ" and previous[6] == "ない"))
        return current[6] in {"て", "ちゃ", "じゃ"} and continuative
    if adjective:
        return ((current[4] == "助動詞-タ" and continuative)
                or (current[:2] == ("接尾辞", "動詞的") and current[7] == "がる"
                    and conjugation.startswith("語幹")))
    if current[:2] == ("接尾辞", "動詞的") and current[7] in {"かねる", "兼ねる"}:
        return continuative
    if current[0] == "形容詞" and current[7] == "ない":
        return previous[4] == "助動詞-タイ" and previous[6] == "たく"
    if current[0] == "助動詞":
        if current[7] in CAUSATIVE_AUXILIARIES or current[4] == "助動詞-ヘン":
            # Sudachi may label the same stem as 未然形 or 連用形.
            return conjugation.startswith(("未然形", "連用形"))
        if current[4] == "助動詞-マス" and previous[:2] == ("接尾辞", "動詞的") and previous[7] in {"かねる", "兼ねる"}:
            return conjugation.startswith(("未然形", "連用形"))
        if current[4] in {"助動詞-タ", "助動詞-マス", "助動詞-タイ"}:
            return continuative and (current[4] != "助動詞-タイ" or current[7] == "たい")
        if current[7] in CONTRACTED_AUXILIARIES or current[7] in {"たがる", "やがる", "てらっしゃる", "てらしゃる"}:
            return continuative
        if current[4] == "助動詞-マイ":
            return conjugation.startswith(("終止形", "連用形", "未然形"))
        if current[4] == "文語助動詞-マジ":
            return conjugation.startswith(("終止形", "連体形"))
        if current[4] == "文語助動詞-ジ":
            return conjugation.startswith("未然形") or (
                continuative and previous[4].startswith(("上一段", "下一段")))
        if current[4] in {"助動詞-ナイ", "助動詞-ヌ", "助動詞-レル", "文語助動詞-ズ"} or current[7] == "しめる":
            return conjugation.startswith("未然形")
    return False


def contracted_oku(initial, trailing, tags):
    """Recognize split とく/どく inflections after a compatible verb stem."""
    if not initial[5].startswith("連用形") or len(trailing) < 2:
        return 0
    connector, stem, *ending = (tags.get(unit[:2]) for unit in trailing)
    if connector is None or stem is None or connector[:2] != ("助詞", "接続助詞"):
        return 0
    expected = "ど" if initial[5] == "連用形-撥音便" else "と"
    if connector[6] != expected:
        return 0
    if stem[0] == "副詞" and stem[6] == "こう":
        return 2
    if not ending or ending[0] is None or stem[0] != "動詞":
        return 0
    following = ending[0]
    if stem[6:8] == ("き", "くる") and following[4] == "助動詞-マス":
        return 2
    if stem[6:8] == ("い", "いる"):
        if following[0] == "助動詞" and following[7] == "てる":
            return 3
        if following[:2] == ("助詞", "副助詞") and following[6] in {"たり", "だり"}:
            return 3
        if (following[4] == "助動詞-タ"
                or following[6] == "て" and verb_ending(stem, following)):
            return 2
    return 0


def contracted_negative(previous, connector, following):
    """Recognize split て/で + ない when Sudachi misses the auxiliary analysis."""
    return (previous[0] == "動詞" and previous[5].startswith("連用形")
            and connector is not None and connector[6] in {"て", "で"}
            and (connector[:2] == ("助詞", "接続助詞") or connector[4] == "助動詞-ダ")
            and following is not None and following[7] == "ない"
            and following[0] in {"助動詞", "形容詞"})


def clothing_stem(tags):
    return tags is not None and tags[6] == "着" and tags[:3] == ("接尾辞", "名詞的", "一般")


def tsu_counter_spans(text, morphemes):
    """Find native counts, including decimal digits followed by a fused つめ."""
    for number, counter in pairwise(morphemes):
        if number.end() != counter.begin() or number.part_of_speech()[:2] != ("名詞", "数詞"):
            continue
        if number.surface() not in TSU_NUMERALS and number.reading_form() not in TSU_NATIVE_READINGS:
            continue
        end = counter.end()
        if (counter.surface() in ("つめ", "ツメ", "ﾂﾒ") and number.surface().isdecimal()
                and number.surface() in TSU_NUMERALS
                and counter.part_of_speech()[:3] == ("名詞", "普通名詞", "一般")):
            end = counter.begin() + 1
        elif (counter.surface() not in ("つ", "ツ", "ﾂ")
              or counter.part_of_speech()[:3] != ("接尾辞", "名詞的", "助数詞")):
            continue
        start = number.begin()
        if (start and (text[start - 1] in KANJI_DIGITS + KANJI_NUMERAL_UNITS + "第"
                       or text[start - 1].isdecimal())
                or start >= 2 and text[start - 1] in ".．・" and text[start - 2].isdecimal()):
            continue
        yield start, end, counter.end()


def has_english_ordinal_suffix(text, start, end):
    if (not text[start:end].isdecimal()
            or start and ORDINAL_NEIGHBOR.fullmatch(text[start - 1])
            or ORDINAL_NEIGHBOR.match(text, end + 2)):
        return False
    digits = numeric_form_key(text[start:end])
    suffix = "th"
    if digits[-2:] not in {"11", "12", "13"}:
        suffix = {"1": "st", "2": "nd", "3": "rd"}.get(digits[-1], suffix)
    return unicodedata.normalize("NFKC", text[end:end + 2]).lower() == suffix


def range_day_readings(text, units):
    return {(start, end): "ニチ"
            for (before, numeral_end, numeral), (start, end, surface) in pairwise(units)
            if surface == "日" and numeral_end == start and ARABIC_NUMERAL.fullmatch(numeral)
            and NUMBER_LIST_OR_RANGE.search(text, 0, before)}


def few_days_readings(units):
    """Read 数日 locally, preserving the selected boundaries."""
    whole = {"数日": "スウジツ", "数日間": "スウジツカン"}
    suffixes = {"日": "ジツ", "日間": "ジツカン"}
    readings = {(start, end): whole[surface] for start, end, surface in units if surface in whole}
    for (start, cut, prefix), (next_start, end, suffix) in pairwise(units):
        if prefix == "数" and cut == next_start and suffix in suffixes:
            readings[start, cut] = "スウ"
            readings[cut, end] = suffixes[suffix]
    return readings


def dated_weekday_symbols(text):
    """Circled kanji can also be part of names, as in 木造DE㊍RU."""
    return {match.span(1): WEEKDAY_SYMBOLS[match[1]] for match in DATE_WEEKDAY_SYMBOL.finditer(text)}


def contextual_reading_defaults(text, units):
    """Supply comparison readings for source-exact units with clear local context."""
    defaults = {match.span(1): WEEKDAY_READINGS[match[1]] for match in DATE_WEEKDAY.finditer(text)}
    defaults.update((match.span(), PLAYSTATION_READINGS[width_key(match[0])]) for match in PLAYSTATION.finditer(text))
    for i, (start, end, surface) in enumerate(units):
        if surface in PARENTHESIZED_READINGS:
            defaults[start, end] = PARENTHESIZED_READINGS[surface][0]
        elif surface == "人" and start and text[start - 1].isnumeric() and text.startswith("前", end):
            defaults[start, end] = "ニン"
        elif surface in NOUN_TAILS:
            defaults[start, end] = NOUN_TAILS[surface]
        elif surface == "日" and i:
            _, previous_end, numeral = units[i - 1]
            if (previous_end == start and ARABIC_NUMERAL.fullmatch(numeral)
                    and numeric_form_key(numeral + surface) not in EXCEPTIONS):
                defaults.setdefault((start, end), "ニチ")
        elif surface == "間" and text.endswith("いつの", 0, start) and text.startswith("に", end):
            defaults[start, end] = "マ"
        elif surface == "何" and text.startswith(("を", "より"), end):
            defaults[start, end] = "ナニ"
        elif i >= 2 and text.endswith("気に", 0, start) and units[i - 2][2] == "気" and units[i - 1][2] == "に":
            if inflection := LIKING_INFLECTION.fullmatch(surface):
                defaults[start, end] = "イ" + katakana(inflection[1])
    return defaults


def is_formula_one(text, start, end):
    if unicodedata.normalize("NFKC", text[start:end]) != "F1":
        return False
    if NON_RACING_F1_SUFFIX.match(text, end):
        return False
    return (FORMULA_ONE_SUFFIX.match(text, end) is not None
            or FORMULA_ONE_CONTEXT.search(text, max(0, start - 40), end + 40) is not None)


@cache
def _designation_dictionary():
    from yomi_lexicon import annotation_dictionary

    return annotation_dictionary()


@lru_cache(maxsize=8192)
def _hyphenated_reading(surface, normalized, dictionary=None):
    # A full entry may exist even if Sudachi selected separate tokens.
    if dictionary is None:
        dictionary = _designation_dictionary()
    key = normalized.lower()
    # NFKC expands ℃ to °C. The registered spelling may use the single symbol.
    forms = [surface, normalized, key]
    if key.startswith("°c-"):
        forms.extend(("℃" + normalized[2:], "℃" + key[2:], "°C" + key[2:]))
    for form in dict.fromkeys(forms):
        for entry in dictionary.lookup(form):
            reading = katakana(entry.reading_form())
            if KANA.fullmatch(reading):
                return reading
    return HYPHENATED_FALLBACKS.get(key)


def hyphenated_designations(text, dictionary=None):
    """Find source spans and readings of established hyphenated forms."""
    for match in HYPHENATED_DESIGNATION.finditer(text):
        normalized = unicodedata.normalize("NFKC", match[0]).translate(HYPHEN_TRANSLATION)
        key = normalized.lower()
        if key in GRAND_PRIX_READINGS:
            tournament = GRAND_PRIX_SUFFIX.match(text, match.end()) or (key == "k-1" and "格闘技" in text)
            reading = GRAND_PRIX_READINGS[key] if tournament else None
        else:
            reading = _hyphenated_reading(match[0], normalized, dictionary)
        yield match, reading


def kanji_place_spans(text, morphemes):
    """Match complete place-value runs covered by consecutive Sudachi numerals."""
    if not any(char in KANJI_NUMERAL_UNITS for char in text):
        return
    numeric = {}
    for m in morphemes:
        if m.begin() >= m.end():
            continue
        if m.part_of_speech()[:2] == ("名詞", "数詞"):
            numeric[m.begin()] = (m.end(), m.end())
        # A preceding numeral can be followed by a dictionary 十人 or 一回.
        # The standalone words remain untouched (the run must span 2+ kanji).
        elif (m.surface(), m.reading_form()) in {("十人", "ジュウニン"), ("一回", "イッカイ")}:
            numeric[m.begin()] = (m.end() - 1, m.end())
    for match in KANJI_NUMERAL_SEQUENCE.finditer(text):
        start, end = match.span()
        numeral = VARIATION_SELECTORS.sub("", match[0])
        if (len(numeral) < 2 or not any(char in KANJI_NUMERAL_UNITS for char in numeral)
                or PLACE_NAME_CONTEXT.match(text, start)):
            continue
        cursor = start
        while cursor < end and cursor in numeric:
            cursor, raw_end = numeric[cursor]
        if cursor == end:
            yield start, end, raw_end, numeral


def _cut_tracer(text, units, cuts, trace):
    """Report only changes, before the next rule can move the same boundaries."""
    previous = cuts.copy()

    def checkpoint(rule):
        nonlocal previous, units
        if cuts != previous:
            after = [(a, b, text[a:b]) for a, b in pairwise(sorted(cuts))]
            trace(rule, units, after)
            previous = cuts.copy()
            units = after

    return checkpoint


def numeric_postprocess(text, units, morphemes=(), *, trace=None, dictionary=None):
    """Apply numeric boundary rules to text without reviewed source readings."""
    cuts = {0, *(end for _, end, _ in units)}
    if trace is not None:
        checkpoint = _cut_tracer(text, units, cuts, trace)
    protected = set()
    # Restore both edges before applying counter rules to the following number.
    for comma in DIGIT_LIST_COMMA.finditer(text):
        cuts.update(comma.span())
        protected.add(comma.span())
    if trace is not None:
        checkpoint("digit_list_comma")
    for start, end, raw_end, numeral in kanji_place_spans(text, morphemes):
        if start not in cuts or raw_end not in cuts:
            continue
        protected.add((start, end))
        # Only lower sections may use four positional digits (二｜万｜五〇〇〇).
        # Keep 一〇万円 and approximations such as 十二三 intact.
        sections = re.split(fr"[{KANJI_LARGE_PLACES}]", numeral)
        if all(KANJI_PLACE_SECTION.fullmatch(section) or (i and KANJI_FOUR_DIGITS.fullmatch(section))
               for i, section in enumerate(sections)):
            cuts.difference_update(range(start + 1, end))
            cuts.update(part.end() for part in KANJI_PLACE_PART.finditer(text, start, end))
    if trace is not None:
        checkpoint("kanji_place_spans")
    fused_starts = set()
    registered_words = {m.begin(): m.end() for m in morphemes
                        if DIGIT_LATIN_WORD.fullmatch(m.surface()) and m.dictionary_id() > 0}
    dictionary_designations = {(m.begin(), m.end()) for m in morphemes
                               if not m.is_oov() and SHORT_DESIGNATION.fullmatch(m.surface())}
    tsu_spans = {(start, end) for start, end, raw_end in tsu_counter_spans(text, morphemes)
                 if start in cuts and raw_end in cuts}
    cuts.update(end for _, end in tsu_spans)
    if trace is not None:
        checkpoint("tsu_counter_spans")
    person_edges = set()
    for start, end, surface in units:
        # Sudachi can return either 2 | 人組 or a single 2人乗り.
        if re.fullmatch("[12１２]?人(?:組|乗り)", surface):
            person_edges.add(start + surface.index("人") + 1)
        if (DAY_DURATION.fullmatch(surface)
                and (surface != "日間" or start and NUMBER_CHARACTER.fullmatch(text[start - 1]))):
            cuts.add(end - 1)
            protected.add((end - 2, end))
    if trace is not None:
        checkpoint("day_duration")
    for match in NUMERAL_FORMS.finditer(text):
        start, end = match.span()
        key = numeric_form_key(match[0])
        if start not in cuts or key not in EXCEPTIONS or (end not in cuts and end not in person_edges):
            continue
        already_fused = cuts.isdisjoint(range(start + 1, end))
        if not already_fused and (key.endswith("つ") or
                                  key.endswith("つ星") and (start, end - 1) not in tsu_spans):
            continue
        protected.add((start, end))
        if (start and text[start - 1] == "第"
                or start >= 2 and text[start - 1] in ".．・" and text[start - 2].isdecimal()
                or key.endswith("日") and text.startswith("経", end) and not ELAPSED_DAYS.match(text, end)):
            continue
        cuts.add(end)
        if key.endswith("日") and NUMBER_LIST_OR_RANGE.search(text[:start]):
            cuts.add(end - 1)
        else:
            cuts.difference_update(range(start + 1, end))
            fused_starts.add(start)
    if trace is not None:
        checkpoint("numeral_forms")
    for start, end in tsu_spans:
        if start in cuts and end in cuts:
            protected.add((start, end))
            cuts.difference_update(range(start + 1, end))
            fused_starts.add(start)
    if trace is not None:
        checkpoint("tsu_counter_spans")
    for match in HUNDRED_YEN_SHOP.finditer(text):
        start, end = match.span()
        if start in cuts and end in cuts:
            cuts.difference_update(range(start + 1, end))
            protected.add((start + 1, end - 1))
            fused_starts.add(start)
    if trace is not None:
        checkpoint("hundred_yen_shop")
    for match in ARABIC_NUMERAL.finditer(text):
        start, end = match.span()
        if text[end:end + 1] in PERCENT_SIGNS:
            cuts.update((end, end + 1))
            protected.update(((end, end), (end + 1, end + 1)))
        if start and text[start - 1] in KANJI_NUMERAL_UNITS:
            cuts.add(start)
            protected.add((start, start))
        if start not in cuts or start in fused_starts:
            continue
        if (registered_end := registered_words.get(start)) is not None and registered_end in cuts:
            protected.add((start + 1, registered_end - 1))
            continue
        ordinal_end = end + 2
        if ordinal_end in cuts and has_english_ordinal_suffix(text, start, end):
            cuts.difference_update(range(start + 1, ordinal_end))
            protected.add((start + 1, ordinal_end - 1))
            continue
        # A dictionary hit inside a numeral (13D analyzed as 1 + 3D)
        # must not fragment the digits.
        if any(i in registered_words for i in range(start + 1, end)):
            cuts.difference_update(range(start + 1, end))
        if end < len(text) and text[end].isalpha():
            cuts.add(end)
            if not LATIN_LETTER.match(text, end):
                protected.add((end, end))
        if end in cuts and start + 1 < end and cuts.isdisjoint(range(start + 1, end)):
            protected.add((start + 1, end - 1))
    if trace is not None:
        checkpoint("arabic_numeral")
    for match in SHORT_DESIGNATION.finditer(text):
        start, end = match.span()
        if start not in cuts or end not in cuts:
            continue
        if is_formula_one(text, start, end):
            cuts.difference_update(range(start + 1, end))
            protected.add((start + 1, end - 1))
        elif text[start + 1] not in DESIGNATION_HYPHENS and (
            (start, end) not in dictionary_designations or unicodedata.normalize("NFKC", match[0]) == "F1"
        ):
            cuts.add(start + 1)
            protected.add((start + 1, start + 1))
    if trace is not None:
        checkpoint("short_designation")
    for match in PLAYSTATION.finditer(text):
        start, end = match.span()
        if start in cuts and end in cuts:
            cuts.difference_update(range(start + 1, end))
            protected.add((start + 1, end - 1))
    if trace is not None:
        checkpoint("playstation")
    joined_symbols = set()
    for match, reading in hyphenated_designations(text, dictionary):
        start, end = match.span()
        cuts.update((start, end))
        if reading:
            cuts.difference_update(range(start + 1, end))
            protected.add((start + 1, end - 1))
            if text[start] in COMPATIBILITY_SYMBOL_READINGS:
                joined_symbols.add(start)
        else:
            for i, char in enumerate(match[0], start):
                if char in DESIGNATION_HYPHENS:
                    cuts.update((i, i + 1))
                    protected.add((i, i + 1))
    if trace is not None:
        checkpoint("hyphenated_designations")
    for match in SONG_ORDINAL.finditer(text):
        if match.start() in cuts:
            counter = match.start("counter")
            cuts.update((counter, counter + 1))
            protected.update(((counter, counter), (counter + 1, counter + 1)))
    if trace is not None:
        checkpoint("song_ordinal")
    # Protect duration cuts even when they were already applied to the baseline.
    for match in re.finditer("日間", text):
        start, end = match.span()
        if start and end - 1 in cuts and end in cuts and NUMBER_CHARACTER.fullmatch(text[start - 1]):
            protected.add((start, end))
    weekdays = dated_weekday_symbols(text)
    for pos, char in enumerate(text):
        if (char in COMPATIBILITY_SYMBOL_READINGS and pos not in joined_symbols) or (pos, pos + 1) in weekdays:
            cuts.update((pos, pos + 1))
            protected.update(((pos, pos), (pos + 1, pos + 1)))
    if trace is not None:
        checkpoint("numeric_symbols")
    # Portions use ニン even for 1 and 2. Require the right edge so that
    # unrelated words such as 前後 are left alone. Keep lexical 一人前 intact.
    for match in re.finditer(r"(?<=[0-9０-９〇零一二三四五六七八九十百千万億兆])人前", text):
        person, end = match.span()
        if end not in cuts:
            continue
        first = person - 1
        if (text[first] == "一" and first in cuts and not (first and text[first - 1].isnumeric())
                and text.startswith(("に", "の", "な", "だ", "です", "とし", "ぶ", "らし", "扱い"), end)
                and not text.startswith(("にぎり", "の量", "の分量", "の料理", "の寿司", "のすし", "の鮨", "の食事"), end)):
            cuts.difference_update((person, person + 1))
        else:
            cuts.update((person, person + 1))
        protected.add((person, person + 1))
    if trace is not None:
        checkpoint("person_portions")
    # Apply after the ordinary digit/counter rules, including on boundary rechecks.
    for match in HITORI_PAIR.finditer(text):
        a, b = match.span()
        if a not in cuts or (a and NUMBER_CHARACTER.fullmatch(text[a - 1])):
            continue
        if match[0].endswith("人") and text.startswith(("前", "分"), b):
            # One serving per person, e.g. 1人1人前.
            if match[0][-2:] in HITORI:
                cuts.add(b - 2)
                if numeric_form_key(text[a:b - 2]) == "1人":
                    cuts.discard(a + 1)
                    protected.add((a, b - 2))
            continue
        if b in cuts:
            cuts.difference_update(range(a + 1, b))
            protected.add((a + 1, b - 1))
    if trace is not None:
        checkpoint("hitori_pair")
    return [(a, b, text[a:b]) for a, b in pairwise(sorted(cuts))], protected


def _trace_inflection(trace, rule, text, start, end, added):
    """The stem may already include earlier endings in this same chain."""
    stop = added[-1][1]
    trace(rule, [(start, end, text[start:end]), *added], [(start, stop, text[start:stop])])


def prepare_units(text, tokenize, original=None, *, trace=None, dictionary=None):
    """Merge inflections while keeping source offsets and validated BCCWJ units."""
    morphemes = tuple(tokenize(text))
    raw = [(m.begin(), m.end(), m.surface(), (*m.part_of_speech(), m.surface(), m.dictionary_form()))
           for m in morphemes if m.begin() != m.end()]
    tags = {(start, end): pos for start, end, _, pos in raw}
    units = checked_units(text, original if original is not None else (row[:3] for row in raw))
    output = []
    i = 0
    while i < len(units):
        start, end, _ = units[i]
        initial = tags.get((start, end))
        if initial is not None and (initial[0] in {"動詞", "形容詞"} or clothing_stem(initial)):
            if initial[0] == "動詞":
                count = contracted_oku(initial, units[i + 1:i + 4], tags)
                if trace is not None and count:
                    _trace_inflection(trace, "contracted_oku", text, start, end, units[i + 1:i + 1 + count])
                i += count
            end = units[i][1]
            previous = tags[units[i][:2]]
            while i + 1 < len(units):
                next_unit = units[i + 1]
                current = tags.get(next_unit[:2])
                following = tags.get(units[i + 2][:2]) if i + 2 < len(units) else None
                if contracted_negative(previous, current, following):
                    if trace is not None:
                        _trace_inflection(trace, "contracted_negative", text, start, end, units[i + 1:i + 3])
                    i += 1
                    next_unit = units[i + 1]
                    current = following
                elif not (verb_ending(previous, current)
                          or (clothing_stem(previous) and current is not None
                              and current[0] == "助動詞" and current[7] in {"てく", "てる"})):
                    break
                elif trace is not None:
                    rule = "clothing_stem" if clothing_stem(previous) else "verb_ending"
                    _trace_inflection(trace, rule, text, start, end, [next_unit])
                i += 1
                end = next_unit[1]
                previous = current
                if current[0] == "助詞":
                    break
                if tuple(unit[2] for unit in units[i - 1:i + 3]) == POLITE_NEGATIVE_PAST:
                    copula = tags.get(units[i + 1][:2])
                    past = tags.get(units[i + 2][:2])
                    if (current[4] == "助動詞-ヌ" and copula is not None and past is not None
                            and copula[4] == "助動詞-デス" and past[4] == "助動詞-タ"):
                        if trace is not None:
                            _trace_inflection(trace, "polite_negative_past", text, start, end, units[i + 1:i + 3])
                        i += 2
                        end = units[i][1]
                        break
        elif (initial is not None and initial[4] in {"助動詞-ダ", "助動詞-デス"}
              and i + 1 < len(units)):
            next_start, next_end, _ = units[i + 1]
            current = tags.get((next_start, next_end))
            if (current is not None and
                    (current[4] == "助動詞-タ"
                     or (initial[6], current[6]) in {("だっ", "たり"), ("なら", "ば")})
                    and verb_ending(initial, current)):
                if trace is not None:
                    _trace_inflection(trace, "verb_ending", text, start, end, [units[i + 1]])
                i += 1
                end = next_end
        output.append((start, end, text[start:end]))
        i += 1
    return numeric_postprocess(text, output, morphemes, trace=trace, dictionary=dictionary)[0] if original is None else output


def regular_verb_parts(text, tokenize):
    """Yield only complete, dictionary-backed verbs joined by the inflection rules."""
    tokens = tuple(m for m in tokenize(text) if m.begin() < m.end())
    starts = {m.begin(): i for i, m in enumerate(tokens)}
    stops = {m.end(): i + 1 for i, m in enumerate(tokens)}
    raw = [(m.begin(), m.end(), m.surface()) for m in tokens]
    for start, end, _ in prepare_units(text, lambda _: tokens, original=raw):
        if start not in starts or end not in stops:
            continue
        parts = tokens[starts[start]:stops[end]]
        if (len(parts) > 1 and parts[0].part_of_speech()[0] == "動詞"
                and not any(m.is_oov() for m in parts)):
            yield (start, end), parts


def regular_verb_readings(text, tokenize):
    return {span: "".join(m.reading_form() for m in parts)
            for span, parts in regular_verb_parts(text, tokenize)}


def regular_verb_matcher(tokenize):
    readings = cache(lambda text: regular_verb_readings(text, tokenize))

    def matches(text, span, surface, reading, *, standalone=True):
        return (readings(text).get(span) == reading
                or (standalone and readings(surface).get((0, len(surface))) == reading))

    return matches


def kanji_digit_runs(text):
    """Yield digit-by-digit numeral spans and their spelling without variation selectors."""
    for match in KANJI_NUMERAL_SEQUENCE.finditer(text):
        digits = VARIATION_SELECTORS.sub("", match[0])
        if DIGIT_RUN.fullmatch(digits):
            yield match.start(), match.end(), digits


def numeral_annotations(text, units, tokens, kaomoji):
    # A digit run may combine adjacent numeral units, but must never split a word.
    lexical = {(token.begin(), token.end()) for token in tokens
               if not token.is_oov() and token.part_of_speech()[:2] in LEXICAL_NOUNS}
    for numeric, group in groupby(units, key=lambda unit: bool(KANJI_NUMERAL_SEQUENCE.fullmatch(unit[2]))):
        if not numeric:
            continue
        parts = list(group)
        a, b = parts[0][0], parts[-1][1]
        run = next(kanji_digit_runs(text[a:b]), None)
        if any(a < end and start < b for start, end in kaomoji):
            continue
        if run is None:
            # A place marker prevents the entire numeral from being a digit run.
            for (_, _, previous), (start, end, surface) in pairwise(parts):
                if (previous[0] in KANJI_LARGE_PLACES and KANJI_FOUR_DIGITS.fullmatch(surface)
                        and DIGIT_RUN.fullmatch(surface)):
                    yield dict(span=(start, end), reading=None, status="intentionally_unannotated_kanji_numeral")
            continue
        _, _, digits = run
        needs_context = (digits in KANJI_DIGIT_CONTEXT_FORMS or (a, b) in lexical
                         or digits == "四六" and text.startswith("時中", b))
        yield dict(span=(a, b), reading=None,
                   status="needs_kanji_numeral_context" if needs_context
                   else "intentionally_unannotated_kanji_numeral")


def weekend_day_parts(match):
    start, end = match.span()
    return ((start, start + 1, "ド"), (start + 1, start + 2, None),
            (start + 2, end, "ニチヨウビ" if end - start == 5 else "ニチヨウ"))


def weekend_day_readings(text):
    return {(start, end): kana for match in WEEKEND_DAY_LIST.finditer(text)
            for start, end, kana in weekend_day_parts(match) if kana}


def initial_dewa_spans(text, tokens):
    match = INITIAL_DEWA.match(text)
    if not match or not tokens:
        return
    start, end = match.span("connective")
    following = next((token for token in tokens if token.begin() >= end and token.surface().strip()), None)
    if (following is not None and following.part_of_speech()[0] in {"動詞", "形容詞"}
            and following.dictionary_form() in DEWA_PREDICATES):
        return
    if DEWA_NEGATIVE_ENDINGS.match(text, end):
        return
    for offset in range(start, end, 2):
        yield offset, offset + 2


NOUN_TAILS = {"業者": "ギョウシャ", "業界": "ギョウカイ", "学部": "ガクブ", "学科": "ガッカ"}


@cache
def _noun_entries():
    return sudachi_b_entries()


def shifted_noun_pair(left, right):
    """Prefer 建設｜業者 over 建設業｜者 when the remaining stem is a B noun."""
    tail = left[-1:] + right
    if len(right) != 1 or tail not in NOUN_TAILS or not re.fullmatch(r"[一-龥々]{3,}", left):
        return None
    stem = left[:-1]
    if any(pos[:2] in LEXICAL_NOUNS for pos, _ in _noun_entries()(stem)):
        return stem, tail
    return None


def is_label_separator(text, start, end):
    """Sudachi also calls the >< between two bracketed labels a face."""
    return (end - start == 2 and text[start:end] in {"><", "＞＜", ">＜", "＞<"}
            and re.search(r"[<＜][^<>＜＞\n]+$", text[:start]) is not None
            and re.match(r"[^<>＜＞\n]+[>＞]", text[end:]) is not None)


def annotation_postprocess(text, units, kaomoji_spans=(), *, raw=(), trace=None):
    """Isolate separators and keep protected expressions and spans whole."""
    cuts = {0, *(end for _, end, _ in units)}
    if trace is not None:
        checkpoint = _cut_tracer(text, units, cuts, trace)
    for pos, char in enumerate(text):
        if char in ANNOTATION_DELIMITERS:
            cuts.update((pos, pos + 1))
        elif char in ">＞" and is_label_separator(text, pos, pos + 2):
            cuts.update((pos, pos + 1, pos + 2))
    if trace is not None:
        checkpoint("annotation_delimiters")
    if dots := list(KATAKANA_MIDDLE_DOT.finditer(text)):
        original_cuts = sorted(cuts)
        for dot in dots:
            cuts.update(dot.span())
        if trace is not None:
            checkpoint("katakana_middle_dot")
        # Match whole words at existing edges, preserving source offsets even
        # when halfwidth katakana and voiced marks fold to fewer characters.
        for i, start in enumerate(original_cuts):
            for j in range(i + 1, len(original_cuts)):
                end = original_cuts[j]
                if end - start > MIDDLE_DOT_WORD_LIMIT:
                    break
                surface = text[start:end]
                if ("・" in surface or "･" in surface) and width_key(surface) in MIDDLE_DOT_WORDS:
                    cuts.difference_update(range(start + 1, end))
        if trace is not None:
            checkpoint("sudachi-middle-dot-words.txt")
    for match in WEEKEND_DAY_LIST.finditer(text):
        if match.start() in cuts and match.end() in cuts:
            parts = weekend_day_parts(match)
            cuts.difference_update(range(match.start() + 1, match.end()))
            cuts.update(end for _, end, _ in parts)
    if trace is not None:
        checkpoint("weekend_day_parts")
    markers = (m.span() for m in PARENTHESIZED_MARKER.finditer(text))
    for rule, spans in (("parenthesized_marker", markers), ("laughter_spans", laughter_spans(text)),
                        ("kaomoji_spans", kaomoji_spans)):
        for start, end in spans:
            cuts.difference_update(range(start + 1, end))
            cuts.update((start, end))
        if trace is not None:
            checkpoint(rule)
    for run in VARIATION_SELECTORS.finditer(text):
        cuts.difference_update(range(max(1, run.start()), run.end()))
    if trace is not None:
        checkpoint("variation_selectors")
    for rule, pattern in (("fixed_expressions", FIXED_EXPRESSIONS), ("fixed_boundaries", FIXED_BOUNDARIES),
                          ("elongated_greetings", ELONGATED_GREETINGS)):
        for match in pattern.finditer(text):
            start, end = match.span()
            if start in cuts and end in cuts:
                cuts.difference_update(range(start + 1, end))
        if trace is not None:
            checkpoint(rule)
    for start, end in initial_dewa_spans(text, raw):
        if start in cuts and end in cuts:
            cuts.discard(start + 1)
    if trace is not None:
        checkpoint("initial_dewa_spans")
    result = checked_units(text, ((a, b, text[a:b]) for a, b in pairwise(sorted(cuts))))
    for i, ((start, cut, left), (_, end, right)) in enumerate(pairwise(result)):
        if pair := shifted_noun_pair(left, right):
            replacement = [(start, cut - 1, pair[0]), (cut - 1, end, pair[1])]
            if trace is not None:
                trace("shifted_noun_pair", result[i:i+2], replacement)
            result[i:i+2] = replacement
    before, result = result, lexical_boundaries(text, result)
    if trace is not None and before != result:
        trace("lexical_boundaries", before, result)
    for rule in approved_boundary_joins():
        before, result = result, join_units(text, result, rule)
        if trace is not None and before != result:
            trace(f"boundary-joins.json/{rule}", before, result)
    joined = apply_dictionary_joins(text, result, raw)
    if trace is not None and result != joined:
        trace("dictionary-boundary-joins.json", result, joined)
    return joined


LEXICAL_SPANS = re.compile(
    r"川内原発|(?:紅|薔薇)石英|精一杯|上半期|下半期|業界|発着|白粉|用紙|糖質量|一期一会|(?<=[0-9０-９])回しました"
    r"|(?:ますっ|ですっ|まーす)(?=[っ!！?？。…]|$)"
)
LEXICAL_SPLITS = {
    "川内原発": 2, "紅石英": 1, "薔薇石英": 2, "回しました": 1,
    "糖質量": 2, "一期一会": 2, "ますっ": 2, "ですっ": 2,
}


def lexical_boundaries(text, units):
    """Only rewrite exact spans, never a substring of a larger Sudachi unit."""
    if not LEXICAL_SPANS.search(text):
        return units
    cuts = {0, *(b for _, b, _ in units)}
    for match in LEXICAL_SPANS.finditer(text):
        a, b = match.span()
        if a not in cuts or b not in cuts:
            continue
        cuts.difference_update(range(a + 1, b))
        if split := LEXICAL_SPLITS.get(match[0]):
            cuts.add(a + split)
    return [(a, b, text[a:b]) for a, b in pairwise(sorted(cuts))]


def particle_toka_spans(tokens):
    tokens = tuple(token for token in tokens if token.begin() != token.end())
    for left, to, ka, right in zip(tokens, tokens[1:], tokens[2:], tokens[3:]):
        if to.surface() != "と" or ka.surface() != "か":
            continue
        if (left.end() != to.begin() or to.end() != ka.begin() or ka.end() != right.begin()
                or to.part_of_speech()[:2] != ("助詞", "格助詞")
                or ka.part_of_speech()[:2] != ("助詞", "副助詞")):
            continue
        if right.surface() != "、" and right.part_of_speech()[0] in {"補助記号", "記号", "空白"}:
            continue
        if left.surface() in {"何", "なん", "なに"}:
            continue
        pos = left.part_of_speech()
        if pos[0] in {"動詞", "形容詞", "助動詞"} and not pos[5].startswith(("終止形", "連体形")):
            continue
        yield to.begin(), ka.end()


def join_connectives(text, units, tokens):
    """Join across existing boundaries so adjacent words keep their original spans."""
    matches = [match.span() for match in CONNECTIVES.finditer(text)]
    if "のに" in text:
        # Prefer concessive のに after copulas, past, negatives and adjectives.
        # Plain verbs also introduce purpose phrases (読むのに時間がかかる).
        for token in tokens:
            start = token.end()
            if not text.startswith("のに", start) or text.startswith(("のには", "のにも"), start):
                continue
            pos = token.part_of_speech()
            if ((pos[0] == "助動詞" and (token.surface() == "な" or pos[4] in {"助動詞-タ", "助動詞-ナイ"}))
                    or (pos[0] == "形容詞" and token.surface().endswith("い"))):
                matches.append((start, start + 2))
    if "とか" in text:
        matches.extend(particle_toka_spans(tokens))
    if not matches:
        return units
    cuts = {0, *(end for _, end, _ in units)}
    for start, end in matches:
        if start in cuts and end in cuts:
            cuts.difference_update(range(start + 1, end))
    return [(a, b, text[a:b]) for a, b in pairwise(sorted(cuts))]


@cache
def kaomoji_dictionary_bodies(kind="bodies"):
    path = Path(__file__).resolve().parents[1] / "lexicon" / f"kaomoji-myon-{kind}.txt"
    return frozenset(KAOMOJI_TEARDROPS.sub("\u0325", line) for line in path.read_text(encoding="utf-8").splitlines())


def kaomoji_extensions(text, spans):
    """Recover verified faces and attach gesture marks to recognized cores."""
    candidates = [match.span() for pattern in (KAOMOJI_TEARS, KAOMOJI_SYMBOL_FORMS, KAOMOJI_STANDALONE)
                  for match in pattern.finditer(text)]
    for match in KAOMOJI_BRACKETS.finditer(text):
        start, end = match.span()
        # Stacked combining rings are one tear trail. Keep offsets in the unmodified text.
        folded = KAOMOJI_TEARDROPS.sub("\u0325", match[1])
        if len(folded) > 32:
            continue
        body = "".join(width_key(folded).split())
        known = any(a <= start and end <= b for a, b in spans)
        left = text[max(0, start - 2):start]
        left_arm, right_arm = left[-1:], text[end:end + 1]
        box_arms = KAOMOJI_BOX_ARMS.get(left_arm) == right_arm
        motion = KAOMOJI_MOTION.search(text, 0, start - 1) if box_arms else None
        bow = (width_key(left_arm) == "m" and width_key(right_arm) == "m"
               and (start < 2 or not ORDINAL_NEIGHBOR.fullmatch(text[start - 2]))
               and (end + 1 >= len(text) or not ORDINAL_NEIGHBOR.fullmatch(text[end + 1])))
        v_eyes = (bow or not ORDINAL_NEIGHBOR.fullmatch(left_arm)) and KAOMOJI_V_EYES.fullmatch(
            width_key(match[1]).strip())
        right_mark = KAOMOJI_RIGHT_GESTURE.match(text, end)
        # A paired half-width hand may be followed immediately by half-width speech.
        paired_hand = ((left_arm in ("ヽ", "ヾ", "Σ") and right_arm == "ﾉ")
                       or (body.startswith("∩") and right_arm == "∩"))
        waving = right_arm in "ﾉノヾゞ" or (left_arm in ("ヽ", "ヾ") and right_arm in "/／")
        gesture = (right_mark or paired_hand) and waving and (
            body in kaomoji_dictionary_bodies("gestures") or KAOMOJI_WAVING_BODY.fullmatch(body))
        scratch = (left_arm in ("f", "ｆ") and body == "-_-;"
                   and (start < 2 or not ORDINAL_NEIGHBOR.fullmatch(text[start - 2])))
        if not (known or v_eyes or scratch or body in KAOMOJI_LITERAL_BODIES
                or (not ORDINAL_NEIGHBOR.fullmatch(left_arm) and
                    (gesture or KAOMOJI_COMPACT_BODY.fullmatch(body) or body in kaomoji_dictionary_bodies()))
                or (motion and KAOMOJI_RUNNING_BODY.fullmatch(body))):
            continue
        outer_start, outer_end = start, end
        if hand := KAOMOJI_POINTING_HAND.search(text, max(0, start - 2), start):
            outer_start = hand.start()
        elif box_arms:
            outer_start, outer_end = (motion.start() if motion else start - 1), end + 1
        elif scratch or KAOMOJI_LEFT_GESTURE.search(left):
            outer_start = start - 1
        elif left and width_key(left[-1]) == "o" and (
                start < 2 or not ORDINAL_NEIGHBOR.fullmatch(text[start - 2])):
            outer_start = start - 1
            if text[end:end + 1] in ("o", "ｏ") and (
                    end + 1 == len(text) or not ORDINAL_NEIGHBOR.fullmatch(text[end + 1])):
                outer_end = end + 1
        if start and end < len(text):
            left_arm, right_arm = width_key(text[start - 1]), width_key(text[end])
            if (left_arm, right_arm) in {("m", "m"), ("_", "_"), ("\\", "/"), ("\\", "_")} and (
                    (start < 2 or not ORDINAL_NEIGHBOR.fullmatch(text[start - 2]))
                    and (end + 1 == len(text) or not ORDINAL_NEIGHBOR.fullmatch(text[end + 1]))):
                outer_start, outer_end = start - 1, end + 1
        if right_mark:
            outer_end = max(outer_end, right_mark.end())
        elif paired_hand:
            outer_end = max(outer_end, end + 1)
        if any(mouth in match[1] for mouth in "<＜") and (spray := KAOMOJI_SNEEZE.match(text, end)):
            outer_end = max(outer_end, spray.end())
        # Include decorations already partially consumed by the gesture match.
        if sparkles := KAOMOJI_SPARKLES.match(text, end):
            marks = set(sparkles[1])
            if marks.intersection("*＊+＋☆★") and marks.intersection("ﾟ゜\u309a。｡.．･・"):
                outer_end = max(outer_end, sparkles.end())
                if prefix := KAOMOJI_SPARKLE_PREFIX.search(text, max(0, start - 4), start):
                    outer_start = prefix.start()
        candidates.append((outer_start, outer_end))

    combined = []
    for start, end in sorted((*spans, *candidates)):
        handshake = (combined and text[combined[-1][1]:start] == "八"
                     and text[combined[-1][1] - 1] in ")）" and text[start] in "(（")
        if combined and (start < combined[-1][1] or handshake):
            combined[-1] = combined[-1][0], max(end, combined[-1][1])
        else:
            combined.append((start, end))
    yield from (span for span in combined if span not in spans)


def prepare_annotation(text, tokenize, *, tuned=True, trace=None, dictionary=None):
    """Return original Sudachi B units and the units sent for boundary review.

    Optional trace(rule, before, after) observes changed layouts in execution
    order. Both lists cover the same source interval, which may be just the
    affected phrase, with (start, end, surface) records in source coordinates.
    """
    tokens = tokenize(text)
    raw, spans = [], []
    for token in tokens:
        start, end = token.begin(), token.end()
        if start == end:
            continue
        raw.append((start, end, token.surface()))
        if token.part_of_speech()[:3] == ("補助記号", "ＡＡ", "顔文字"):
            spans.append((start, end))
    for start, end in faces(text):
        if start and end < len(text) and text[start - 1] in "\\＼" and text[end] in "/／":
            start, end = start - 1, end + 1
        spans.append((start, end))
    spans = [(start, end - 1 if text[end-1] in "ノﾉ" and re.match(r"[ァ-ヺーｦ-ﾟ]", text[end:end+1])
              else end) for start, end in spans if not is_label_separator(text, start, end)]
    spans += list(kaomoji_extensions(text, spans))
    kaomoji = []
    for start, end in sorted(spans):
        if selectors := VARIATION_SELECTORS.match(text, end):
            end = selectors.end()
        if kaomoji and start < kaomoji[-1][1]:
            kaomoji[-1] = kaomoji[-1][0], max(kaomoji[-1][1], end)
        else:
            kaomoji.append((start, end))
    inflected = prepare_units(text, lambda _: tokens, trace=trace, dictionary=dictionary)
    prepared = join_connectives(text, inflected, tokens)
    if trace is not None and inflected != prepared:
        trace("join_connectives", inflected, prepared)
    units = annotation_postprocess(text, prepared, kaomoji, raw=tokens, trace=trace)
    if tuned:
        before, units = units, apply_learned_boundaries(units, tokens, kaomoji)
        if trace is not None and before != units:
            trace("learned-boundaries.json", before, units)
    numeral_runs = (list(numeral_annotations(text, units, tokens, kaomoji))
                    if KANJI_NUMERAL_SEQUENCE.search(text) else [])
    if numeral_runs:
        cuts = {0, *(end for _, end, _ in units)}
        for run in numeral_runs:
            start, end = run["span"]
            cuts.difference_update(range(start + 1, end))
        before, units = units, checked_units(text, ((a, b, text[a:b]) for a, b in pairwise(sorted(cuts))))
        if trace is not None and before != units:
            trace("numeral_annotations", before, units)
    return dict(text=text, sudachi_b=raw, units=units, kaomoji_spans=kaomoji, kanji_digit_runs=numeral_runs,
                annotation_postprocess_version=ANNOTATION_POSTPROCESS_VERSION)
