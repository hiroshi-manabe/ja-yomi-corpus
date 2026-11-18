"""Recognize boilerplate at the end of company listings using independent page cues."""
import re
import unicodedata

FIELDS = re.compile(r"(?m)^\s*[-・]?\s*(会社名|資本金|設立年|電話番号|住所)\s*$")
DIRECTORY = (
    re.compile(r"相見積[もり]*"),
    re.compile(r"比較されている会社|最近.{0,12}比較されたサービス"),
    re.compile(r"発注先業者データベース"),
    re.compile(r"比較しておきたい類似サービス"),
    re.compile(r"会員登録.{0,24}自社の情報を編集"),
    re.compile(r"ビジネスマッチングサイトでは知ることのできない"),
)
COPY = re.compile(r"相見積もり|自社の情報を編集|自社の強みをPRして|実績や評判・クチコミ|"
                  r"ビジネスマッチングサイトでは知ることのできない|比較しておきたい類似サービス|"
                  r"発注先業者データベースを誇る.{0,16}にお任せ")


def listing_shape(text):
    normalized = unicodedata.normalize("NFKC",text)
    return (len(set(FIELDS.findall(normalized))) >= 2
            and sum(bool(pattern.search(normalized)) for pattern in DIRECTORY) >= 2)


def is_directory_copy(surface):
    return bool(COPY.search(unicodedata.normalize("NFKC",surface)))


def boilerplate_indices(text, parts):
    if not listing_shape(text):
        return set()
    return {i for i,part in enumerate(parts) if is_directory_copy(part.text)}
