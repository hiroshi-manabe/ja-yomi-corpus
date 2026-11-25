"""Narrow body-passage grades after checking original context, local layout, and topic continuity."""

import re

import body_selection as base
import keyword_risk
from passage_methods import source_fragments
from privacy_context import withheld_fragment_indices

CONTROL = re.compile(r"再度お試し|メールアドレス.{0,12}(?:公開|必須)|引用をストック|引用できません|"
                     r"(?:当サイト|当店|お気軽に|ご不明な点|ご質問|お電話).{0,24}(?:お問い合わせ|ご連絡ください)|"
                     r"フォローしてください|広告が消せます|このフォーム|コメントを残す")
SECTION = re.compile(r"^(?:[①-⑳㊀-㊉]|(?:STEP|Step|ステップ|ステージ)\s*[0-9０-９]|"
                     r"[0-9０-９]+(?:[-－ー．.、）)]+[0-9０-９]*)+[\s　]*|[一二三四五六七八九十]+、)|"
                     r"�|■|[◆▶▷]|[ぁ-ゖ][。！？!?][」』]?[\s　]*(?:→|⇒)")
BAD_START = re.compile(r"^(?:に(?:設定|入力|変更|指定|対応|表示|なる|します)|には(?:なり|でき|なら)|"
                       r"で(?:設定|実行|行うこと)|まして|しながらも|たところです|だということです[。])")
TALK = re.compile(r"じゃん|だよ|だね|だな|よね|かな|ちゃっ|なんだ|だっけ|ですよね|だろ|けど|"
                  r"ほんと|まじで|よかった|思った|どうしよう|[（(]笑[）)]|[ｗw]+$")
LAUGHTER_END = re.compile(r"(?<=[ぁ-ゖァ-ヺ一-龯])[ 　]*[wｗ]{1,4}$")
INSTRUCTION = re.compile(r"(?:設定|接続|起動|再起動|実行|更新|選択|入力|保存|取り付け|取り外し|"
                         r"取り出|取り込|読み込|差し込|開き|押し|切り替え|確認|指定)")
LISTING = re.compile(r"ランキング|おすすめ[０-９0-9]+選|の方法はこちら|通販|まとめ速報|関連記事|反応まとめ")


def _unpunctuated_is_supported(texts, j):
    center = texts[j]
    left, right = texts[j-1], texts[j+1]
    if any(LISTING.search(x) for x in (left, center, right)):
        return False
    laughter = LAUGHTER_END.search(center)
    if laughter and base.PREDICATE.search(center[:laughter.start()]):
        return True
    if center.startswith(("「", "『")) and center.endswith(("」", "』")):
        return any(TALK.search(x) or re.search(r"(?:言|話|答|尋|会話|頷|笑|聞)", x) for x in (left, center, right))
    marked = [bool(TALK.search(x) or base.SPEAKER.search(x)) for x in (left,center,right)]
    if marked[1] and sum(marked) >= 2:
        return True
    technical = any(base.TECHNICAL.search(x) for x in (left, center, right))
    return technical and bool(INSTRUCTION.search(center)) and sum(bool(INSTRUCTION.search(x)) for x in (left, center, right)) >= 2


def evaluate_document(text, *, is_template=None, withheld_spans=frozenset()):
    """Return stricter variants in the same mask slots and stable source coordinates as body_selection."""
    fragments = list(source_fragments(text))
    hidden = withheld_fragment_indices(text, fragments) | {
        i for i, f in enumerate(fragments) if (f.start, f.end) in withheld_spans}
    barrier = {(fragments[i].start, fragments[i].end) for i in hidden}
    # Local controls, separators, corrupted glyphs and clipped starts break supporting context as well.
    surfaces = [f.text for f in fragments]
    barrier.update((f.start, f.end) for f in fragments if CONTROL.search(f.text) or SECTION.search(f.text)
                   or BAD_START.search(f.text))
    risk = keyword_risk.assess(s for i,s in enumerate(surfaces) if i not in hidden)
    if risk and risk.sentences >= 30 and risk.concentrated >= .18 and risk.neighboring_overlap <= .16:
        return fragments, {k:set() for k in ("body","body_strict","body_prose","body_conversation",
                                              "body_strict_prose","body_strict_conversation")}
    # Source-clipped speaker turns or instructions can have plausible endings.
    # Drop an unpunctuated form unless the adjacent utterances support its route.
    for j, f in enumerate(fragments):
        if not 0 < j < len(fragments)-1 or any(k in hidden for k in (j-1,j,j+1)):
            continue
        stem = base.FORM.sub("", f.text).rstrip(base.CLOSING).rstrip()
        if not base.END.search(stem) and not _unpunctuated_is_supported(surfaces, j):
            barrier.add((f.start,f.end))
    return base.evaluate_document(text, is_template=is_template, withheld_spans=barrier)
