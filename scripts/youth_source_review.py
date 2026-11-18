"""A narrow source-format diagnostic for linked personal correspondence by minors."""

import re
import unicodedata


SCHOOL = re.compile(r"中学[校生1-3一二三]?|高校[生1-3一二三]?|高等学校|(?:高|中)[1-3一二三](?:生|女子|男子|の|です|で、)|"
                    r"(?:1[0-7]|[５-９5-9])歳|部活|同じクラス|同級生|クラスメイト")
RELATION = re.compile(r"片[想思]い|恋愛|恋人|彼氏|彼女が(?:い|でき)|彼女のこと|好きな(?:人|子|男子|女子|先輩|同級生)|"
                      r"[人先輩同級生]のことが好き|付き合[ういえおっ]|つきあ[ういえおっ]|思いを伝え|告白(?:し|され|する|したい)|"
                      r"ふられ|振られ|両[想思]い|デート")
PERSONAL = re.compile(r"私(?:は|が|の|に|を|も)|わたし(?:は|が|の|に|を|も)|僕(?:は|が|の|に|を|も)|"
                      r"ぼく(?:は|が|の|に|を|も)|俺(?:は|が|の|に|を|も)|自分(?:は|が|の|に|も)|"
                      r"(?:高校生|中学生|高[1-3一二三]|中[1-3一二三]|[0-9]{1,2}歳)(?:の女子|の男子|です)")
CORRESPONDENCE = re.compile(r"質問者|相談者|お悩み相談|恋愛相談|みんなの相談|投稿者|質問内容|相談内容|"
                            r"アドバイス(?:を|ください)|回答(?:者|数|受付|日時)|ベストアンサー|教えてください|教えて下さい|"
                            r"どう(?:すれば|したら)(?:いい|良い|よい)|どう思いますか")
PROFILE = re.compile(r"プロフィール|(?:ニックネーム|ハンドルネーム|ペンネーム|質問者|投稿者|相談者|お名前)[：:\s]|"
                     r"[@＠][A-Za-z0-9_]{2,}|(?:さん|くん|ちゃん)[（(].{0,24}(?:歳|才|県|市|区)|"
                     r"(?:回答|質問)(?:した|された)?(?:人|ユーザー)の.{0,6}(?:ページ|情報|一覧)")
LINK = re.compile(r"部活|部員|部長|同じ部|先輩|後輩|同じクラス|同級生|クラスメイト|隣のクラス|学年が|"
                  r"同じ学校|同じ中学|同じ高校|通って(?:いる|いた)(?:高校|中学)|学校名|同じ塾")
FICTION = re.compile(r"(?:小説|漫画|ドラマ|映画|物語|作中|劇中|架空)の(?:主人公|登場人物|あらすじ|設定|世界)|"
                     r"(?:主人公|ヒロイン)が|本作では|あらすじ[：:、。\n]|架空の(?:相談|人物|事例)")


def components(source):
    """Distinguish a source's topic, correspondence, linkability and fiction."""
    text = unicodedata.normalize('NFKC', source)
    return {name: bool(rx.search(text)) for name, rx in (
        ('school', SCHOOL), ('relationship', RELATION), ('personal', PERSONAL),
        ('correspondence', CORRESPONDENCE), ('profile', PROFILE),
        ('social_link', LINK), ('fiction', FICTION))}


def needs_youth_privacy_review(source):
    """Route genuinely linked personal correspondence for contextual assessment.

    A private school or romantic subject alone gives no evidence of disclosure.
    Keep the source-level requirement because sidebars can also supply a profile.
    """
    f = components(source)
    return all(f[k] for k in ('school','relationship','personal','correspondence','profile','social_link')) and not f['fiction']
