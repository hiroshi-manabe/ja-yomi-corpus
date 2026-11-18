"""Refer a source-linked account of consequential physical impairment or clinical treatment."""

import re
import unicodedata

import correspondence_review
import personal_source_review

# A place to ask a question is not automatically a linked account. Require a
# profile, signed byline or author account in addition to a personal assertion.
SIGNED = re.compile(
    r"(?:投稿者|執筆者|著者|筆者|回答者|質問者|ライター|管理人)[：:]\s*[^\s。、]{2,22}|"
    r"著者プロフィール|この記事を書いた人|この記事の執筆者|"
    r"(?:ニックネーム|ハンドルネーム|自己紹介)[：:]\s*[^\s。、]{2,16}|"
    r"[@＠][A-Za-z0-9_]{2,}|(?:さん|くん|ちゃん)[（(].{0,22}(?:歳|才|県|市|区)"
)
ACCOUNT_FORMAT = re.compile(
    r"ブログ|日記|レビュー|書いてい(?:る|ます)|記事を書|筆者|著者|執筆|投稿|"
    r"質問|相談|回答|体験|使ってみ|買ってみ|こんにちは|こんにちわ"
)
SELF = re.compile(
    r"(?:私|わたし|僕|ぼく|俺|あたし|自分)(?:自身)?[はがのにも]|"
    r"自分自身|わたしです|[まし]た私|(?:かかりつけ|主治医)の|"
    r"(?:を|で)(?:骨折|負傷|受傷|入院|手術)しました"
)
REGION = re.compile(
    r"手のひら|手首|指先|膝|ひざ|関節|腰|首|肩|喉|のど|耳|視力|片目|両目|"
    r"腕|肘|脚|足|背中|皮膚|手足|全身|呼吸|意識|声帯|頸|腱|脊椎"
)
# Requiring a functional consequence separates an episode from ordinary
# soreness or body posture in general sport, fitness and product writing.
FUNCTION = re.compile(
    r"(?:歩|立|動|曲げ|伸ば|曲げ伸ばし|握|持ち上げ|飲み込|"
    r"息|呼吸|ものを見|目を開け|起き上が|寝返り|階段の上り下り)"
    r"[^。！？!?\n]{0,8}(?:できな|出来な|られな|けな|てな|困難|不能)|"
    r"(?:歩行|聴力|視力|意識|日常生活|通勤|通学)[^。！？!?\n]{0,9}(?:困難|不能|失っ|支障)|"
    r"(?:杖|松葉杖|車椅子|車いす|補聴器)[^。！？!?\n]{0,8}(?:生活|使う|必要|手放せ|頼る)"
)
CLINICAL_EVENT = re.compile(
    r"骨折|負傷|手術(?:を|し|後)|入院(?:し|中|を)|退院(?:し|後)|診断され|処方され|"
    r"投薬を受け|救急搬送|ギプス|リハビリ|後遺症|麻痺"
)
COURSE = re.compile(
    r"先[日週月]|昨[日年月]|その[後日]|当時|以来|しばらく|数(?:日|週|か月|ヶ月)|"
    r"[0-9一二三四五六七八九十]+(?:日間|週間|か月|ヶ月|年前)|"
    r"今も|今でも|毎日|ずっと|長引|回復|再発|生活に|続けて|通院"
)
EXPERIENCED = re.compile(
    r"な(?:った|りました|って)|ようにな|できなかった|出来なかった|"
    r"しまい|しまって|でした|ました|られなかった|支障が出た"
)
PUBLIC_FRAME = re.compile(
    r"架空の|例文|小説の主人公|漫画の主人公|作中|劇中|登場人物|症例問題|"
    r"という設定|もしも|と仮定|(?:でき|歩け)ない場合|患者さんが|"
    r"一般に|一般的に|ガイドラインによ|障害者の方は|利用者の方が"
)


def needs_linked_health_review(source):
    """Return a whole-source referral, without assigning a diagnosis to anyone."""
    text = unicodedata.normalize("NFKC", source)
    if not SIGNED.search(text) or not (
        ACCOUNT_FORMAT.search(text) or correspondence_review.QA.search(text)
    ):
        return False
    for event in FUNCTION.finditer(text):
        # 「動いてな。」 is an affirmative conversational ending. A negative
        # ability verb needs the rest of its inflection, e.g. 「立てなくなった」.
        if event.group().endswith(("られな", "けな", "てな")) and not text.startswith(
            ("い", "かっ", "く"), event.end()
        ):
            continue
        nearby = text[max(0, event.start() - 200) : event.end() + 200]
        immediate = text[max(0, event.start() - 65) : event.end() + 65]
        before = text[max(0, event.start() - 65) : event.start()]
        clause = re.split(r"[。！？!?\n]", before)[-1] + event.group()
        if (
            REGION.search(clause)
            and SELF.search(nearby)
            and EXPERIENCED.search(nearby)
            and (COURSE.search(nearby) or CLINICAL_EVENT.search(nearby))
            and not (
                PUBLIC_FRAME.search(immediate)
                or personal_source_review.FICTIONAL.search(immediate)
            )
        ):
            return True
    return False
