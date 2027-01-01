"""Context-specific comparison defaults. Never supply these as API answers."""
from functools import cache
import json
from pathlib import Path
import re

from bccwj_ruby import LATIN_LETTER_READINGS, width_key
from yomi_local_defaults import numeric_reading

SOURCE = Path(__file__).resolve().parents[1] / "lexicon" / "contextual-readings.json"
NOMINAL = re.compile(r"[一-龥々ァ-ヶーA-Za-zＡ-Ｚａ-ｚ]$")
PREFIX = frozenset("各全第大初再御新旧本現何毎当同超前後両別他次多某")
SUFFIXES = {
    ("組", "クミ"): "グミ", ("棟", "ムネ"): "トウ", ("不足", "フソク"): "ブソク",
    ("作り", "ツクリ"): "ヅクリ", ("使い", "ツカイ"): "ヅカイ", ("造り", "ツクリ"): "ヅクリ",
    ("払い", "ハライ"): "バライ", ("通り", "トオリ"): "ドオリ", ("会社", "カイシャ"): "ガイシャ",
    ("本", "ホン"): "ボン", ("気味", "キミ"): "ギミ", ("川", "カワ"): "ガワ",
    ("飯", "ハン"): "メシ", ("畑", "ハタケ"): "バタケ",
    ("風呂", "フロ"): "ブロ", ("小屋", "コヤ"): "ゴヤ", ("棚", "タナ"): "ダナ",
    ("仕立て", "シタテ"): "ジタテ", ("代わり", "カワリ"): "ガワリ",
}
# Keep productivity separate from lexical exclusions such as 各会社.
NON_COMPOUND = set("明日 昨日 今日 毎日 現在 当時 当該 昨年 本日 一部 自分 直接 結構 チョット 最近 後日 次第 等".split())

# Compare the same span only. In particular a suffix's default does not change
# the first-use counter or rendaku review that runs independently of this pass.
LEXICAL = {
    ("餃子", "ギョーザ"): "ギョウザ", ("含み損", "フクミソン"): "フクミゾン",
    ("取引所", "トリヒキショ"): "トリヒキジョ", ("柴犬", "シバケン"): "シバイヌ",
    ("四つ", "ヨンツ"): "ヨッツ", ("α", "アルファー"): "アルファ",
}
AFTER = {
    ("所", "ショ"): ("ジョ", set("授与 訓練 案内 休憩 遥拝 集会 育成 料金 研修 換金 給水".split())),
    ("時", "トキ"): ("ジ", set("洗い 書き込み 申し込み 入れ替え 夕食 ログイン 伺い 引き上げ 受け取り".split())),
    ("帰り", "カエリ"): ("ガエリ", {"美容院", "旅行", "学校", "会社", "仕事"}),
    ("部屋", "ヘヤ"): ("ベヤ", {"子ども", "子供", "仕事", "支度", "作業", "二人"}),
    ("味", "ミ"): ("アジ", {"味噌", "醤油", "抹茶", "うすしお"}),
    ("畑", "ハタケ"): ("バタケ", {"そば"}),
}
EVENT_DAYS = set("調査 参加 船積み チェックアウト 配送 オープン 活動 寄港 開校 開始 受け取り 放送 記録 予定 輸送".split())
MEASURES = set("メートル m cm 円 年 年生 日 ヶ月 か月 キロ".split())


def nominal(word):
    return word not in PREFIX and not word.isnumeric() and bool(NOMINAL.search(word))


def explicit(word, current, prev, nxt):
    if reading := LEXICAL.get((word, current)):
        return reading
    suffix = AFTER.get((word, current))
    if suffix and prev in suffix[1]:
        return suffix[0]
    if word == "日" and current in {"ヒ", "ニチ"} and prev in EVENT_DAYS:
        return "ビ"
    if word == "方々" and current == "ホウボウ" and prev.endswith(("な", "た", "る", "の")):
        return "カタガタ"
    if word == "気味" and current == "キミ" and re.fullmatch("[一-龥ァ-ヶ].*[りしれ]", prev):
        return "ギミ"
    if word == "箱" and current == "バコ" and (prev in {"や", "ひと"} or prev.endswith(("た", "る", "い"))):
        return "ハコ"
    if word == "日本" and nxt in {"一", "国内", "初"}:
        return "ニホン"
    if word == "元" and prev in {"令和", "平成", "昭和", "大正", "明治"} and nxt == "年":
        return "ガン"
    if word == "一期" and nxt == "一会":
        return "イチゴ"
    if word == "一" and current == "イチ":
        if nxt in {"機", "食", "頭", "作", "社", "種類", "滴", "カ所", "回戦", "期生"}:
            return "イッ"
        if nxt == "組" and prev.endswith("人"):
            return "ヒト"
        if prev != "第" and not prev.isnumeric() and nxt in {"粒", "袋", "晩", "桁", "皿"}:
            return "ヒト"
    if word == "数十" and nxt in {"個", "本"}:
        return "スウジュッ"
    if word == "分" and prev.isnumeric() and nxt == "咲き":
        return "ブ"
    if word == "分間" and prev.isdecimal() and (minute := numeric_reading(width_key(prev), "分", "")):
        return minute + "カン"
    if word == "月" and prev == "ひと":
        return "ツキ"
    if word == "何" and current == "ナン" and (
            nxt in {"不自由", "一つ", "屋", "派", "それ", "する", "フェチ"} or nxt.startswith("やって")):
        return "ナニ"
    if word == "数" and prev in {"", "、", "「", "は", "その"} and nxt in {"に", "で", "を", "が", "の"}:
        return "カズ"
    if word in {"J", "Ｊ"} and (nxt == "リーグ" or width_key(nxt) in {"1", "2", "3"}):
        return "ジェイ"
    # Leave the unit reading after a quantity and the potentially lexical G1 alone.
    if len(word) == 1 and nxt.isdecimal() and not prev.isdecimal() and width_key(word) in "KMNLHT":
        return LATIN_LETTER_READINGS[width_key(word)]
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
    if word == "使い" and prev in {"回", "個"}:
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


def predict(table, word, old, prev, nxt, *, matched=None):
    if fixed := explicit(word, old, prev, nxt):
        return fixed
    if (word, old) in SUFFIXES or word in {"付", "付け", "勝手", "日本"}:
        # An explicit exception (e.g. 会社説明会) must survive the learned pass.
        return None
    options = table.get(word, {}).get(old, {})
    if options:
        votes = {options[f] for f in features(prev, nxt) if f in options}
        if len(votes) == 1:
            if matched is not None:
                matched.extend(f for f in features(prev, nxt) if f in options)
            return votes.pop()


def tuned_defaults(units, baseline, *, trace=None):
    result = {}
    for i, (a, b, word) in enumerate(units):
        old = baseline.get((a, b))
        if not old and word.lower() != "wordpress":
            continue
        prev = units[i-1][2] if i else ""
        nxt = units[i+1][2] if i+1 < len(units) else ""
        rule = "tuned_defaults"
        if word == "分" and prev.isdecimal() and i >= 2 and units[i-2][2] == "徒歩" and nxt == "の":
            reading = numeric_reading(width_key(prev), "分", "")
        elif word == "位" and old == "イ" and i >= 2 and units[i-2][2].isnumeric() and width_key(prev) in MEASURES:
            reading = "クライ"
        elif word == "月" and not prev.isnumeric() and nxt.isdecimal() and i+2 < len(units) and units[i+2][2] == "回":
            reading = "ツキ"
        elif word == "便" and prev == "の" and i >= 2 and units[i-2][2] == "交通":
            reading = "ベン"
        else:
            matched = [] if trace is not None else None
            reading = predict(rules(), word, old, prev, nxt, matched=matched)
            if trace is not None:
                rule = f"{SOURCE.name}[{','.join(matched)}]" if matched else "explicit"
        if reading:
            result[a, b] = reading
            if trace is not None and reading != old:
                trace(rule, {(a, b): old} if old is not None else {}, {(a, b): reading})
    return result
