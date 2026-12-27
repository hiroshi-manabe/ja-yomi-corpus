"""Conservative local boundary preferences from reviewed documents."""
from functools import cache
import json
from pathlib import Path
import re

from yomi_sudachi_core import excluded_headwords

MODEL = Path(__file__).resolve().parents[1] / "lexicon" / "learned-boundaries.json"
KATAKANA = re.compile(r"[ァ-ヺー]{2,}")
# Sudachi's JoinKatakanaOovPlugin emits a synthetic word, but is_oov() can
# return false for it. A normal lexicon entry always has a real word ID.
JOINED_KATAKANA = 0x0fffffff


@cache
def rules():
    if MODEL is None:
        return {}, set(), set()
    data = json.loads(MODEL.read_bytes())
    joins = {}
    for a, b, left, right in data["joins"]:
        joins.setdefault((a, b), set()).add((left, right))
    return joins, set(data["parts"]), set(data["keep"])


def katakana_cut(word, parts):
    """Abstain on ambiguity, including competition from another plausible cut."""
    if len(word) < 6 or not KATAKANA.fullmatch(word):
        return None
    cuts = [i for i in range(2, len(word) - 1) if word[:i] in parts and word[i:] in parts]
    # The ending of e.g. メロディオン is not the component オン.
    if len(cuts) == 1 and word[cuts[0]:] not in {"オン", "オフ"}:
        return cuts[0]
    return None


def allow_join(pair, left, right):
    if pair in excluded_headwords():
        return False
    # Preserve productive particles in 誰でもね and でもあります. The
    # interrogative in なんていう is also distinct from emphatic なんて.
    if pair == "でも":
        return left in {"^", "、", "「", "。"} and not right.startswith(
            ("あ", "有", "在", "な", "無", "ござ", "御座", "いけ"))
    if pair == "ども":
        return left in {"^", "はい"}  # greeting only, not the particles in と言えども
    if pair == "なんて":
        return not right.startswith(("いう", "いっ", "いわ", "いえ", "いい", "言", "云"))
    return True


def apply_learned_boundaries(units, tokens, kaomoji):
    """One pass over the original layout. Do not chain predictions."""
    joins, parts, keep = rules()
    result = []
    raw = None
    i = 0
    while i < len(units):
        a, b, word = units[i]
        if i + 1 < len(units) and (contexts := joins.get((word, units[i + 1][2]))):
            start, end, following = units[i + 1]
            left = units[i - 1][2] if i else "^"
            right = units[i + 2][2] if i + 2 < len(units) else "$"
            if (b == start and (("", "") in contexts or (left, "") in contexts or ("", right) in contexts)
                    and allow_join(word + following, left, right)
                    and not any(a < z and x < end for x, z in kaomoji)):
                result.append((a, end, word + following))
                i += 2
                continue
        i += 1
        cut = katakana_cut(word, parts)
        if cut and word not in keep and not any(a < z and x < b for x, z in kaomoji):
            if raw is None:
                raw = {(m.begin(), m.end()): m for m in tokens}
            # Keep both actual dictionary words and approved postprocessing joins.
            token = raw.get((a, b))
            if token is not None and (token.is_oov() or token.word_id() == JOINED_KATAKANA):
                result.extend(((a, a + cut, word[:cut]), (a + cut, b, word[cut:])))
                continue
        result.append((a, b, word))
    return result
