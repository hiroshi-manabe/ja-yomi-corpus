"""Whole-source eligibility for automatic selection from the private upstream pool."""

import re
import unicodedata

import privacy_context as context


# A broad topic signal moves a source into the positive-evidence path. These
# classes describe the subject, not whether an author or patient is identifiable.
HEALTH = re.compile(r"病気|[疾持難心糖性闘]病|病歴|病名|病状|入院|退院|病院|患者|医師|歯医者|"
                    r"クリニック|診察|診断|診療|治療|通院|受診|症状|症例|施術|手術|外科|内科|"
                    r"薬局|処方|服薬|投薬|投与|薬剤|抗がん|抗癌|抗うつ|感染|陽性|濃厚接触|"
                    r"検診|疾患|障害|障がい|妊娠|不妊|産後|出産|排卵|月経|余命|"
                    r"皮膚炎|大腸炎|虫歯|矯正|頭痛|偏頭痛|腰痛|体調不良|精神科|メンタルヘルス")
INTIMATE = re.compile(r"性的|性被害|性犯罪|性暴力|性の悩み|性行為|性交|セックス|妊活|"
                      r"カミングアウト|同性愛|レズビアン|バイセクシャル|ゲイ|性自認|不倫|"
                      r"慰謝料|離婚|妊娠中絶|虐待|児童相談所|家庭内暴力|いじめ|自殺|自傷")
LEGAL_FINANCE = re.compile(r"容疑|被疑者|被告|被害者|加害者|前科|逮捕|送検|実刑|起訴|取調べ|"
                           r"取り調べ|訴追|刑事事件|判決|犯行|性加害|負債|多重債務|借金|自己破産|"
                           r"個人再生|強制退去|債務整理|生活保護|差し?押|滞納|雇い止め")
CASE_FORMAT = re.compile(r"体験(?:談|記|ブログ)|闘病|闘病記|症例|相談(?:内容|事例|者|室|掲示板)|"
                         r"お悩み相談|質問(?:主|者|掲示板)|お客様の(?:声|感想)|"
                         r"(?:患者|お客様|利用者|お客さま|患者さま|患者様|来院者)(?:さん|様)?(?:の|からの)(?:声|口コミ|感想|体験)|"
                         r"口コミ|クチコミ|レビューを投稿|体験を(?:お話|紹介)|匿名希望|名無し|"
                         r"プロフィール|自己紹介|管理人|ブログ|日記|掲示板|Q[&＆]A|一問一答")
PERSONAL = re.compile(r"自分[はがも]|自分自身|自分の(?:体|病|症状|患部|手術|親|夫|妻)|"
                      r"わが子|わたくし|家内|かかりつけ|主治医|かかったとき|転院|"
                      r"入院中|服用中|入院歴|治療歴|術後[0-9一二三四五六七八九十]|"
                      r"臨床例|体験しました|と言われました|と診断|と告げられ|もらいました|"
                      r"(?:[0-9]{1,3}歳|[1-9]0代).{0,12}(?:男性|女性|主婦|会社員)|"
                      r"(?:職員|入所者|生徒|従業員|社員|隊員|利用者).{0,16}(?:陽性|感染|濃厚接触)")
NONPUBLIC = re.compile(r"知り合い|交際相手|パートナー|同僚|同級生|家族の者|お客様の感想|お客様の声|"
                       r"裁判員|被害児童|一般の方|一般男性|一般女性")
NEUTRAL = re.compile(r"統計|推計|調査結果|割合|発生率|利用率|生存率|罹患率|研究結果|ガイドライン|"
                     r"予防|検診|制度|法令|条例|法案|手引き|方針|定義|総説|教育|全体|一般的|"
                     r"早期発見|対策|政策|報告書|リスク|病原体|メカニズム|治療法|予算|教材")
WORK = re.compile(r"映画|小説|漫画|マンガ|ドラマ|演じ|主演|登場人物|物語|あらすじ|フィクション")
PUBLIC_WORK = re.compile(r"国会|衆議院|参議院|内閣|省庁|首相|大統領|議会|議員|議決|"
                         r"研究所|学術|学会|動物病院|獣医")


def qualifies_source(source):
    """Return whether the whole source can enter automatic selection.

    Apply to original text before keeping any locator. A positive decision is
    eligibility for selection; upstream privacy and quality checks still apply.
    High-risk sources require unrelated vetted supplementary material to restore
    coverage if it is subsequently found insufficient.
    """
    text = unicodedata.normalize("NFKC", source)
    if not (HEALTH.search(text) or INTIMATE.search(text) or LEGAL_FINANCE.search(text)
            or context.SENSITIVE.search(text) or context.FORENSIC.search(text)
            or context.FERTILITY_PROCEDURE.search(text)):
        return True
    # A page can describe both a public subject and a private secondary party.
    # Search its entire text for evidence of attribution and page type before
    # considering generic, fictional or public framing.
    if (CASE_FORMAT.search(text) or PERSONAL.search(text) or NONPUBLIC.search(text)
            or context.DIRECT_ACCOUNT.search(text) or context.PROFILE.search(text)
            or context.RELATIVE.search(text) or context.SELF.search(text)
            or context.NONPUBLIC_PARTY.search(text) or context.QUESTIONER.search(text)
            or context.TESTIMONIAL.search(text) or context.MINOR_ACCOUNT.search(text)):
        return False
    # Honorifics alone can refer to authors/performers or anonymous patients.
    # For a risky topic do not attempt to infer a public identity from the name.
    if context._named(text):
        return False
    return bool(NEUTRAL.search(text) or WORK.search(text) or PUBLIC_WORK.search(text))
