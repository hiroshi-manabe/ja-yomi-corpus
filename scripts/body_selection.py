"""Select interior sentences in contiguous body prose or continuous informal utterances."""

import re
from collections import Counter
from dataclasses import dataclass

import keyword_risk
from passage_methods import FORM, Fragment, _source_records
from privacy_screen import private_spans, public_fragment_mask
from prose_passages import balanced_delimiters
from strict_selection import strict_reasons

END = re.compile(r"[。！？!?]+$")
HIRA = re.compile(r"[ぁ-ゖ]")
PARTICLE = re.compile(r"から|まで|より|とは|ので|ても|って|[はがをにへでも]")
# Require evidence of a complete clause, including punctuated nominal endings.
PREDICATE = re.compile(
    r"(?:です|[まみ]す|でした|ません|でしょう|だろう|だっ[たけ]|なかった|かった|ない|たい|ほしい|"
    r"らしい|ようだ|そうだ|べきだ|[いきぎしじちにびみりっ]た|[いん]だ|[いっ]てる|[てで]いる|"
    r"[一-龯々][くぐすむぶるうつぬ]|[あ-ん][くぐすむぶる]|[あ-ん]える|[あ-ん]う|ください|下さい|だ|じゃん|だっけ|なんだ|なの|"
    r"かな|なのか|よね|のか|どう[？?]?)"
    r"(?:かね|よね|んだ|んです|よ|ね|か|な|わ|ぞ|ぜ|よな|の|さ)?$"
)
NOMINAL_TAIL = re.compile(r"(?:[一-龯々ァ-ヺ]ー*|こと|もの|わけ|つもり|はず|まま|ところ)$")
INCOMPLETE = re.compile(r"(?:という|であること|などの|における|といった|に対する|ということは|"
                        r"けれども|けれど|ましたが|ですが|だったが|したが|しており|であり|であって|"
                        r"なので|ですので|ますので|ましたので|ましたら|でしたら|なくて|でしか|てからの)$")
LAYOUT = re.compile(r"^[・●○■□▶▷▼▲※＊*#★☆◆◯◎【]|^[-–—]\s|^[0-9０-９]{1,3}[.)）:：]\s*|"
                    r"[|｜]|https?://|www\.|\.(?:com|jp)/|(?:…|\.\.\.|・・・)$|[■★●▶▼]")
# Match complete notice endings, not a tutorial or a quotation of a warning.
JS_NOTICE = (
    r"(?:JavaScript\s*(?:の設定\s*)?(?:"
    r"が無効(?:です|になっています|になっております)|"
    r"を有効に(?:して[、,]?(?:ご利用|ご覧|アクセス|再読み込み)?(?:ください|下さい)|"
    r"する必要があります|するとご利用いただけます)|"
    r"が無効の場合は、?.{0,40}すべての機能を利用することができません|"
    r"がオンになっていないため、?一部ご利用いただけない機能があります|"
    r"を有効にする方法については「JavaScriptの設定方法」をご覧ください|"
    r"を変更する方法はこちら)|^このページはJavaScriptを使用しています)[。.!！]?$"
)
INTERFACE = re.compile(
    JS_NOTICE + r"|"
    r"(?:コメント|返信|投票|引用|ブックマーク|お気に入り|カート|ログイン|会員登録|ユーザー登録|"
    r"メニュー|クッキー|Cookie|ブラウザ|フォーム|リンク|ボタン|チェックボックス|パスワード).{0,15}"
    r"(?:してください|下さい|できません|しました|されます|を表示|を追加|ご覧|無効|必須|を押)|"
    r"(?:記事をシェア|こちらをクリック|クリックして|クリックすると|シェアする|この記事をシェア|この記事への|"
    r"再度お試し|ご利用ガイド|利用規約|プライバシーポリシー|免責事項|必須項目|会員限定|"
    r"関連記事|あわせて読みたい|前の記事|次の記事|記事一覧|つづきを読む|続きを読む|\b続きを見る\b|"
    r"このサイトでは|あなたの評価|お問い合わせフォーム|ページの先頭|無断転載|買い物かご|"
    r"カートに入|送料無料|在庫切れ|詳細はこちら|こちらからご覧|ご予約はこちら)|"
    r"(?:JavaScript|クッキー|Cookie)\s*を有効にして(?:ご利用|アクセス|再読み込み)|"
    r"(?:JavaScript|クッキー|Cookie)\s*が有効ではない環境.{0,80}設定を変更する必要|"
    r"^(?:PDFファイルをご覧いただくには|お持ちでない方は.{0,45}(?:ダウンロード|インストール)|"
    r"より良いウェブサイトにするために、?ページのご感想|"
    r"ページのご感想をお聞かせ|.{0,28}へのお問い合わせは専用フォームをご利用)|"
    r"^(?:(?:この|こちらの|の)?記事は.{0,35}(?:ご契約者様限定|有料会員限定|購読者限定)|"
    r"(?:ご?契約|会員登録|ログイン|購読)すると続きをお読みいただけ|"
    r"(?:ご?契約|ご?登録|会員登録)されている方は.{0,55}ログイン)|"
    r"^(?:(?:Twitter|X|Facebook|Instagram)(?:でも|で)最新(?:記事|情報)をチェック|"
    r"(?:商品をお持ちでしたら|この商品にはまだ).{0,20}(?:クチコミ|口コミ)|"
    r"Kindle\s*端末は必要ありません|無料\s*Kindle\s*アプリのいずれかをダウンロード|"
    r"無料アプリを入手するには、?Eメールアドレスを入力|"
    r"(?:関連|おすすめ)記事(?:の一覧)?をご覧|"
    r"詳しくは[、,]?(?:以下|下記)の(?:ページ|リンク)をご覧(?:ください|下さい)[。.!！]?$)",
    re.I,
)
FUSION = re.compile(r"[】〕][\s　]+|^.{2,24}[:：][\s　]+|[\s　]+(?:今回[はの]|今回は|こちらは|皆さん|"
                    r"こんにちは|本日は|おはよう|このページ|この製品|この商品|私[はが]|僕[はが])|"
                    r"^.{3,30}(?:について|のまとめ|のご紹介|の方法|とは|レポート|ランキング)[\s　]+\S|"
                    r"^[^、。\s　]{3,28}(?:まとめ|ランキング|レビュー|の方法|徹底解説)(?:今回は|私[はが]|今日[はの])")
DEPENDENT_HEAD = re.compile(r"^(?:を|が(?:あり|行|でき)|という|とのこと|てい(?:る|ます)|していましたが|"
                            r"にもかかわらずという|かもしれ|であったこと)")
SPEAKER = re.compile(r"^[一-龯ぁ-ゖァ-ヺ]{1,8}[：:]")
TECHNICAL = re.compile(r"[A-Za-z]{2,}|プログラム|配線|端子|電圧|変換|回路|構成|装置|関数|パラメータ")
INFORMAL = re.compile(r"じゃん|だよ|だね|だな|よね|かな|って|ちゃっ|なんだ|だっけ|ですよね|だろ|[笑ｗw]")
CLOSING = "」』）)]】”’"
QUOTE_CONTINUATION = re.compile(r"^(?:と(?:言|いう|話|思|尋|呼|聞|感じ)|って|を|[にはがのへ](?:[ぁ-ゖ]|[一-龯]))")
LINE_END = re.compile(r"\r\n|[\n\r]")


@dataclass
class Signal:
    part: Fragment
    body: bool
    informal: bool
    punctuated: bool


def _signal(part, marks, public, repeated):
    text = part.text
    tail = FORM.sub("", text).rstrip(CLOSING).rstrip()
    punctuation = END.search(tail)
    stem = tail[:punctuation.start()].rstrip() if punctuation else tail
    verdict = Signal(part, False, False, bool(punctuation))
    if not public or marks or repeated or not 7 <= len(text) <= 210:
        return verdict
    if (not balanced_delimiters(text) or LAYOUT.search(text) or INTERFACE.search(text)
            or FUSION.search(text) or DEPENDENT_HEAD.search(text) or INCOMPLETE.search(stem)
            or any(reason != "short_without_stop" for reason in strict_reasons(text))):
        return verdict
    # More than one inter-script space is permitted in English technical names;
    # an internal gap separating Japanese clauses or a title needs stronger provenance.
    if re.search(r"[一-龯ぁ-ゖァ-ヺ][ 　]+[一-龯ぁ-ゖァ-ヺ]", text):
        return verdict
    with_speaker = SPEAKER.match(stem)
    utterance = stem[with_speaker.end():].lstrip() if with_speaker else stem
    # A noun can close a clause. Require punctuation and a clause cue so a
    # standalone label does not supply the same evidence.
    if len(HIRA.findall(utterance)) < 3 or not (
            PREDICATE.search(utterance)
            or punctuation and NOMINAL_TAIL.search(utterance) and PARTICLE.search(utterance)):
        return verdict
    # Speaker tags are allowed only in the conversational route.
    spoken = (with_speaker or text.startswith(("「", "『")) or INFORMAL.search(text)
              or (punctuation and punctuation[0][-1] in "！？!?"))
    verdict.body = bool(punctuation and not with_speaker and len(text) >= 12 and PARTICLE.search(utterance))
    verdict.informal = bool(spoken or not punctuation)
    return verdict


def evaluate_document(text, *, is_template=None, withheld_spans=frozenset()):
    """Return the established source fragments and both grades plus passage-route membership.

    Body sentences need a facing predicate on each side. The stronger grade
    requires two on each side. A conversational route can qualify continuous
    turns, diaries, and unpunctuated technical descriptions. No text is rewritten.
    """
    raw = list(_source_records(text))
    parts = [part for part, _, _, _ in raw]
    public = public_fragment_mask(parts, private_spans(text))
    public = {i for i in public if (parts[i].start, parts[i].end) not in withheld_spans
              and not (is_template and is_template(parts[i].text))}
    masks = {k: set() for k in ("body", "body_strict", "body_prose", "body_conversation",
                                 "body_strict_prose", "body_strict_conversation")}
    risk = keyword_risk.assess(parts[i].text for i in sorted(public))
    if risk and risk.warrants_review():
        return parts, masks
    counts = Counter(parts[i].text for i in public)
    signals = [_signal(p, marks, i in public, counts[p.text] > 1) for i, (p, _, marks, _) in enumerate(raw)]
    # Identity of each original boundary matters. For example Yahoo! and a quote
    # with a following quotative can look locally punctuated despite being joined.
    breaks = [True] * (len(parts) + 1)
    for i in range(1, len(parts)):
        before, after = parts[i-1], parts[i]
        gap = text[before.end:after.start]
        blank = len(LINE_END.findall(gap)) > 1
        broken = (before.text.endswith(("!", "！")) and not gap and re.search(r"[A-Za-zＡ-Ｚａ-ｚ][!！]$", before.text)
                  or before.text.endswith(("」", "』")) and QUOTE_CONTINUATION.match(after.text))
        breaks[i] = bool(blank or broken or i-1 not in public or i not in public)
        if broken:
            signals[i-1].body = signals[i-1].informal = False
            signals[i].body = signals[i].informal = False
    for i, center in enumerate(signals):
        for width, prefix in [(1, "body"), (2, "body_strict")]:
            left, right = i-width, i+width
            if left < 0 or right >= len(signals) or any(breaks[left+1:right+1]):
                continue
            local = signals[left:right+1]
            if all(x.body for x in local):
                masks[prefix+"_prose"].add(i)
            elif (center.informal and all(x.informal or x.body for x in local)
                  and sum(x.informal for x in local) >= width+1):
                # Explicit punctuated conversation can occur within one source
                # line; undelimited turns must each be distinct physical lines.
                if all(s.punctuated or (j == len(local)-1 or LINE_END.search(
                        text, s.part.end, local[j+1].part.start)) for j, s in enumerate(local)):
                    masks[prefix+"_conversation"].add(i)
    masks["body"] = masks["body_prose"] | masks["body_conversation"]
    for route in ("body_strict_prose", "body_strict_conversation"):
        masks[route].intersection_update(masks["body"])
    masks["body_strict"] = masks["body_strict_prose"] | masks["body_strict_conversation"]
    return parts, masks
