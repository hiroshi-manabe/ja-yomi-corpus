"""Conservative eligibility checks on transient source text and neighboring context."""

import re


KANJI = r"[一-龯々髙﨑]"
CONTACT = re.compile(
    r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}|"
    r"(?<![0-9０-９])(?:0[5789]0|０[５７８９]０)[-－ー\s]?[0-9０-９]{4}[-－ー\s]?[0-9０-９]{4}(?![0-9０-９])|"
    r"(?:電話番号|携帯番号|個人番号|マイナンバー)\s*[：:]?\s*[0-9０-９][-ー－ 0-9０-９]{7,}"
)
IDENTITY = re.compile(
    rf"{KANJI}{{1,6}}(?:さん|ちゃん|氏|様|くん|君|被告|容疑者|被害者|受刑者)|"
    rf"{KANJI}{{2,4}}[ 　]+{KANJI}{{1,4}}|(?:私|わたし|僕|ぼく|俺|あたし|うちの|夫|妻|母|父|息子|娘|彼氏|彼女)|"
    r"実名|本名|住所|勤務先|生年月日|通っている学校|アカウント名|ハンドルネーム|[@＠][A-Za-z0-9_]{2,}"
)
SENSITIVE = re.compile(
    r"逮捕|前科|犯罪歴|不起訴|起訴され|送検|指名手配|懲役|実刑|刑務所|容疑者|性被害|性犯罪|"
    r"暴行され|性加害|強姦|レイプされ|自殺未遂|自傷|精神科|精神疾患|うつ病|発達障害|"
    r"診断され|診断を受け|病歴|病名|持病|罹患|投薬|服薬|陽性(?:だった|でした|判定)|"
    r"入院(?:した|しました|している)|不妊治療|中絶|性病|被差別|借金(?:を抱え|まみれ)|"
    r"性癖|性的指向|カミングアウト|性交渉|浮気(?:した|された)|不倫(?:して|した)|"
    r"セックス(?:した|をした|しました)|虐待(?:した|を受け|された)"
)
DIRECT_DISCLOSURE = re.compile(r"(?:容疑者|被告人)の(?:住所|自宅|実名)|(?:実名|本名|住所)(?:を晒|をさら|を特定|はこちら)")
POSSIBLE_NAME = re.compile(rf"{KANJI}{{2,8}}(?:（[0-9０-９]{{1,3}}歳?）|\([0-9０-９]{{1,3}}歳?\))")


def private_spans(source, radius=160):
    """Return merged codepoint ranges to withhold. Keep ranges in memory only.

    Mark identifiers and sensitive disclosures near a personal reference before
    sampling. This heuristic also withholds some public-figure or fictional
    cases. Further private-source review can still discover missed disclosures.
    """
    ranges = [(m.start(), m.end()) for pattern in (CONTACT, DIRECT_DISCLOSURE)
              for m in pattern.finditer(source)]
    for hit in SENSITIVE.finditer(source):
        left = max(0, hit.start() - radius)
        right = min(len(source), hit.end() + radius)
        context = source[left:right]
        if IDENTITY.search(context) or POSSIBLE_NAME.search(context):
            ranges.append((left, right))
    merged = []
    for left, right in sorted(ranges):
        if merged and left <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], right))
        else:
            merged.append((left, right))
    return merged


def public_fragment_mask(fragments, withheld_ranges):
    """Linear sweep over nonoverlapping ordered source spans."""
    eligible = set()
    j = 0
    for i, fragment in enumerate(fragments):
        while j < len(withheld_ranges) and withheld_ranges[j][1] <= fragment.start:
            j += 1
        if j == len(withheld_ranges) or fragment.end <= withheld_ranges[j][0]:
            eligible.add(i)
    return eligible
