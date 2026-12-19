"""Frozen contextual reading preferences for local comparison only."""
from functools import cache
import json
from pathlib import Path

# Weights in integer thousandths of a logit. A margin of 2 corresponds
# to about 88% confidence under the model, independent of the API result.
MIN_MARGIN = 2000
SOURCE = Path(__file__).resolve().parents[1] / "lexicon" / "reading-classifier.json"
PAIRS = {"方": ("ホウ", "カタ"), "行って": ("イッテ", "オコナッテ"),
         "良い": ("ヨイ", "イイ"), "身体": ("シンタイ", "カラダ")}
PARTICLES = frozenset("は も を に で が から の と や へ より".split())


@cache
def model():
    return json.loads(SOURCE.read_bytes())


def _kind(c):
    if not c:
        return "edge"
    if c.isnumeric():
        return "number"
    if "一" <= c <= "鿿":
        return "kanji"
    if "ァ" <= c <= "ヶ" or c == "ー":
        return "katakana"
    if "ぁ" <= c <= "ゖ":
        return "hiragana"
    return "other"


def features(text, units, i, reading):
    start, end, word = units[i]
    left, right = text[max(0, start - 9):start], text[end:end + 9]
    prev = units[i - 1][2] if i else ""
    nxt = units[i + 1][2] if i + 1 < len(units) else ""
    lk, rk = _kind(left[-1:]), _kind(right[:1])
    yield "bias"
    yield "local:" + reading
    yield "left:" + lk
    yield "right:" + rk
    yield "shape:" + lk + ":" + rk
    yield "prev:" + prev
    yield "next:" + nxt
    yield "both:" + prev + "|" + nxt
    for k in range(1, 4):
        if len(left) >= k:
            yield "<" + left[-k:]
        if len(right) >= k:
            yield ">" + right[:k]
    if prev in PARTICLES:
        yield "after-particle"
    if nxt in PARTICLES:
        yield "before-particle"
    if word == "方":
        if prev.endswith(("る", "い", "な", "う", "た", "く", "いで", "んだ")):
            yield "adnominal"
        if left.endswith(("た", "だ", "する", "る")):
            yield "verb"
        if left.endswith(("の", "な")):
            yield "nominal"
        if left.endswith(("上の", "下の", "右の", "左の", "北の", "南の", "西の", "東の",
                          "後ろの", "奥の", "前の", "自分の", "最初の", "最後の", "こちらの", "そちらの")):
            yield "direction"
        if left.endswith(("多くの", "他の", "こんな", "どんな", "こういう", "そういう", "全ての",
                          "初めての", "お住まいの", "在住の", "一般の", "者の", "員の", "学生の")):
            yield "people"
        if right.startswith(("がいい", "が良", "がよ", "が好", "が強", "が大", "が高", "が安",
                             "が簡単", "がお得", "が楽", "が便利", "が美味", "を選")):
            yield "comparative"
        if right.startswith(("がい", "もい", "が居", "のご", "同士", "向け", "限定", "には",
                             "にお", "の中", "が多", "も多")):
            yield "audience"
    elif word == "行って":
        if "を" in left:
            yield "accusative"
        if prev in {"に", "へ", "から", "まで", "と"}:
            yield "destination"
        if nxt.startswith(("い", "お", "まい", "ゆ")):
            yield "auxiliary"
        if nxt.startswith(("き", "来", "み", "見", "く", "帰")):
            yield "motion"
    elif word == "良い":
        if left.endswith(("たら", "れば", "えば", "けば", "て", "ても", "でも", "方が", "ほうが",
                          "気持ち", "かっこ", "格好", "カッコ", "天気")):
            yield "casual"
        if right.startswith(("ね", "な", "か", "でしょ", "よ", "ん", "と", "の", "じゃ", "です", "だ", "わ")):
            yield "casual-end"


def prediction(word, active, weights):
    margin = sum(weights.get(f, 0) for f in active)
    if abs(margin) >= MIN_MARGIN:
        return PAIRS[word][margin > 0]


def classifier_defaults(text, units, baseline):
    """Only override a known pair when the contextual model has a wide margin."""
    result = {}
    for i, (a, b, word) in enumerate(units):
        if word not in PAIRS or (old := baseline.get((a, b))) not in PAIRS[word]:
            continue
        if reading := prediction(word, features(text, units, i, old), model().get(word, {})):
            if reading != old:
                result[a, b] = reading
    return result
