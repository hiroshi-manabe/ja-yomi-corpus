"""Context-specific comparison defaults. Never supply these as API answers."""
from functools import cache
import json
from pathlib import Path
import re

SOURCE = Path(__file__).resolve().parents[1] / "lexicon" / "contextual-readings.json"
NOMINAL = re.compile(r"[一-龥々ァ-ヶーA-Za-zＡ-Ｚａ-ｚ]$")
PREFIX = frozenset("各全第大初再御新旧本現何毎当同超前後両別他次多某")
SUFFIXES = {
    ("組", "クミ"): "グミ", ("棟", "ムネ"): "トウ", ("不足", "フソク"): "ブソク",
    ("作り", "ツクリ"): "ヅクリ", ("使い", "ツカイ"): "ヅカイ", ("造り", "ツクリ"): "ヅクリ",
    ("払い", "ハライ"): "バライ", ("通り", "トオリ"): "ドオリ", ("会社", "カイシャ"): "ガイシャ",
    ("本", "ホン"): "ボン", ("気味", "キミ"): "ギミ", ("川", "カワ"): "ガワ",
    ("飯", "ハン"): "メシ", ("畑", "ハタケ"): "バタケ",
}
# Keep productivity separate from lexical exclusions such as 各会社.
NON_COMPOUND = set("明日 昨日 今日 毎日 現在 当時 当該 昨年 本日 一部 自分 直接 結構 チョット".split())


def nominal(word):
    return word not in PREFIX and not word.isnumeric() and bool(NOMINAL.search(word))


def explicit(word, current, prev, nxt):
    if word == "日本" and nxt in {"一", "国内"}:
        return "ニホン"
    if word == "勝手" and prev == "使い":
        return "ガッテ"
    if word in {"付", "付け"} and prev.endswith("日") and (prev == "日" or prev[:-1].isdecimal()):
        return "ヅケ"
    if word == "四" and nxt in {"人", "時", "年"}:
        return "ヨ"
    if word in {"七", "九"} and nxt in {"月", "時"}:
        return "シチ" if word == "七" else "ク"
    if word == "本" and prev == "万":
        return "ボン"
    if word == "後" and prev == "この" and not nominal(nxt):
        return "アト"
    if word == "実" and nxt in {"を", "が"}:
        return "ミ"
    if word == "数" and prev == "その" and nxt in {"を", "は", "が", "、", "も", "に"}:
        return "カズ"
    if word == "人" and current == "ニン" and re.fullmatch(r"[ァ-ヴー]{2,}|東京|京都|大阪|宇宙", prev):
        return "ジン"
    if word == "付" and current == "ツケ" and re.search(r"[ァ-ヶーA-Za-z]$", prev):
        return "ツキ"
    if word == "組" and prev in {"ひよこ", "うさぎ", "さくら", "すみれ"}:
        return "グミ"
    if word == "通り" and prev == "まで":
        return "ドオリ"
    if word.lower() == "wordpress":
        return "ワードプレス"
    if (word, current) not in SUFFIXES or not nominal(prev) or prev in NON_COMPOUND:
        return None
    if word == "会社" and nxt.startswith(("説明", "案内", "概要", "情報")):
        return None
    if word in {"作り", "払い", "使い", "造り"} and nxt.startswith(
            ("始め", "続け", "やす", "辛い", "すぎ", "過ぎ", "ながら", "たい", "にくい")):
        return None
    return SUFFIXES[word, current]


def features(prev, nxt):
    if prev.isalnum():
        yield "left:" + prev
    if nxt.isalnum():
        yield "right:" + nxt
    if nominal(prev):
        yield "compound"
    if prev.isdecimal():
        yield "counter"
    if len(prev) > 1 and "ぁ" <= prev[-1] <= "ゖ":
        yield "ending:" + prev[-1]
    if len(nxt) > 1 and "ぁ" <= nxt[0] <= "ゖ":
        yield "start:" + nxt[0]


@cache
def rules():
    return json.loads(SOURCE.read_bytes())


def predict(table, word, old, prev, nxt):
    if fixed := explicit(word, old, prev, nxt):
        return fixed
    if (word, old) in SUFFIXES or word in {"付", "付け", "勝手", "日本"}:
        # An explicit exception (e.g. 会社説明会) must survive the learned pass.
        return None
    options = table.get(word, {}).get(old, {})
    if options:
        votes = {options[f] for f in features(prev, nxt) if f in options}
        if len(votes) == 1:
            return votes.pop()


def tuned_defaults(units, baseline):
    result = {}
    for i, (a, b, word) in enumerate(units):
        old = baseline.get((a, b))
        if not old and word.lower() != "wordpress":
            continue
        prev = units[i-1][2] if i else ""
        nxt = units[i+1][2] if i+1 < len(units) else ""
        if reading := predict(rules(), word, old, prev, nxt):
            result[a, b] = reading
    return result
