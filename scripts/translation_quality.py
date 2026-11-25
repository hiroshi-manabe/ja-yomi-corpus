"""Mark overt translation defects at their original source offsets."""

import hashlib
from pathlib import Path
import re
import unicodedata
from urllib.parse import urlsplit

from passage_methods import source_fragments
import surface_polish
from surface_polish import WARRANTY_PARTICLE, reasons


AUTOMATIC_TRANSLATION_NOTICE = re.compile(
    r"(?m)^(?:※\s*)?(?:この|本)(?:ページ|サイト|記事|文章|回答|コンテンツ)(?:の日本語(?:版|訳))?[はを、 ]{1,4}"
    r"[^。！？\n]{0,44}(?:機械翻訳|自動翻訳|Google翻訳)[^。！？\n]{0,16}"
    r"(?:され(?:てい)?ます|されたものです|しています|しました|によるものです)"
)
TRANSLATED_ARTICLE_NOTICE = re.compile(
    r"(?m)^(?:※\s*)?(?:(?:この記事|本記事|以下の文章)は[^。！？\n]{3,100}"
    r"(?:を(?:日本語に)?翻訳(?:した(?:もの)?です|しています|しました)|を日本語に訳した(?:もの)?です|"
    r"の(?:日本語)?(?:翻訳|抄訳)(?:版)?です)|"
    r"(?:この記事|本記事|本稿)は[^。！？\n]{3,100}(?:日本語訳|和訳)にしたものです|"
    r"日本語(?:版|訳)[ \t]*[：:][^\n]{1,70}\n原文[ \t]*[：:]\s*https?://)"
)
TRANSLATED_TITLE = re.compile(
    r"\A[^\r\n。]{4,90}(?:試訳|私訳|邦訳|和訳)[】）」』) ]{0,3}\r?\n"
)
TRANSLATOR_CREDIT = re.compile(
    r"(?m)^[ \t]*(?:\((?:翻訳|訳):[ \t]*[^()\r\n。!?]{2,45}\)"
    r"|\[(?:日本語版|日本語訳|翻訳):[ \t]*[^\[\]\r\n。!?]{2,45}\])[ \t]*$"
)
LOCALIZATION_PLACEHOLDER = re.compile(r"(?im)^translation missing: ja(?:-JP)?\.[\w.]+")
BROKEN_LOCALIZED_CLAUSE = re.compile(r"を(?:吸収|透過|反射|供給)を(?:遮断|制限|抑制|防止)")
FOREIGN_REPORT_CITATION = re.compile(r"(?im)^\s*\(CDC[,、 ]{1,3}MMWR[,、 ]")
FOREIGN_REPORT_WORDING = re.compile(r"対策指針を(?:もって|もち)|記述された(?:予防)?対策指針|(?:対策|指針)をもち[、,､]")
DIPLOMATIC_CALQUE = re.compile(r"中日関係|高度に重視|相互信頼を増強|世代友好|戦略的互恵関係")
SOURCE_LANGUAGE_FIELD = re.compile(r"(?m)^[ \t-]*元記事の言語[：:]")
ABRIDGED_DATE_FIELD = re.compile(r"(?m)^[ \t-]*抄訳記事公開日[：:]")
JOURNAL_TRANSLATION_ROUTE = re.compile(r"^/ja-jp/[a-z][a-z0-9]+/\d+/\d+/[a-z]+\d+(?:/|$)")
OVERSEAS_TV_INTERVIEW = re.compile(r"^/feature/kaidra-[a-z0-9-]*interview/?$")
INTERVIEW_ANSWER = re.compile(r"(?m)^(?:──|――)[^\r\n]{8,150}\r?\n(「[^\r\n]+」)[ \t]*$")
MISMATCHED_REQUIREMENTS = re.compile(
    r"(?:税関|セキュリティ|規制|運用)要件[^。！？\n]{0,16}品質最適化を解消"
)
MISMATCHED_INCLUSION = re.compile(
    r"(?:製品|商品)とサービスは[^。！？\n]{3,100}(?:ブランド|機能|アプリケーション)が含まれてい(?:ます|る)"
)


def overlays(text, url=""):
    """Return evidence and ranges for sentences whose wording suggests translation damage."""
    normalized = unicodedata.normalize("NFKC", text)
    introduction = normalized[:1100]
    if AUTOMATIC_TRANSLATION_NOTICE.search(introduction):
        return {"explicit_automatic_translation_notice": [(0, len(text))]}
    if (TRANSLATED_ARTICLE_NOTICE.search(introduction) or TRANSLATED_TITLE.search(normalized.lstrip())
            or TRANSLATOR_CREDIT.search(normalized)
            or SOURCE_LANGUAGE_FIELD.search(introduction) and ABRIDGED_DATE_FIELD.search(introduction)):
        return {"explicit_translated_article_notice": [(0, len(text))]}
    if LOCALIZATION_PLACEHOLDER.search(introduction) and BROKEN_LOCALIZED_CLAUSE.search(normalized):
        return {"damaged_localized_product_page": [(0, len(text))]}
    if (FOREIGN_REPORT_CITATION.search(normalized) and len(FOREIGN_REPORT_WORDING.findall(normalized)) >= 2
            and re.search(r"(?:米国|アメリカ)\s*(?:\r?\n|$)", introduction[:250])):
        return {"literal_translation_of_attributed_foreign_report": [(0, len(text))]}
    try:
        source = urlsplit(url)
        source_path = source.path
    except ValueError:
        source_path = ""
    else:
        if source.hostname in {"natureasia.com", "www.natureasia.com"} and JOURNAL_TRANSLATION_ROUTE.match(source_path):
            return {"japanese_edition_of_international_journal_article": [(0, len(text))]}
        if source.hostname in {"tvguide.or.jp", "www.tvguide.or.jp"} and OVERSEAS_TV_INTERVIEW.match(source_path):
            answers = [answer.span(1) for answer in INTERVIEW_ANSWER.finditer(text)]
            if answers:
                return {"published_translation_of_interview_answers": answers}
    if (source_path.startswith(("/jpn/", "/ja/", "/ja-jp/"))
            and len(set(DIPLOMATIC_CALQUE.findall(normalized))) >= 4):
        return {"literal_rendering_on_japanese_diplomatic_page": [(0, len(text))]}
    warranty = WARRANTY_PARTICLE.search(normalized)
    requirements = MISMATCHED_REQUIREMENTS.search(normalized)
    if not (warranty or requirements):
        return {}
    parts = list(source_fragments(text))
    result = {}
    if warranty:
        spans = [(parts[i].start, parts[i].end) for i, marks in reasons(text, parts).items()
                 if "warranty_particle" in marks]
        if spans:
            result["warranty_particle"] = spans
    if requirements:
        spans = []
        for part in parts:
            value = unicodedata.normalize("NFKC", part.text)
            nearby = unicodedata.normalize("NFKC", text[max(0, part.start - 350):part.end + 350])
            if (MISMATCHED_REQUIREMENTS.search(value)
                    or MISMATCHED_INCLUSION.search(value) and MISMATCHED_REQUIREMENTS.search(nearby)):
                spans.append((part.start, part.end))
        if spans:
            result["corroborated_translation_collocations"] = spans
    return result


def fingerprint():
    paths = (Path(__file__), Path(surface_polish.__file__))
    return {path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in paths}


class TranslationScreen:
    """Apply visible wording evidence and independently verified source archives."""

    def __init__(self, manifest=None, revision=None):
        if manifest and manifest["revision"] != revision:
            raise ValueError("Translation source records use a different FineWeb2 revision")
        self.scopes = [(s["host"], s["path"], s.get("entire_archive", False), s.get("witness"))
                       for s in manifest["scopes"]] if manifest else []

    def overlays(self, text, url):
        try:
            address = urlsplit(url)
            host = (address.hostname or "").rstrip(".").removeprefix("www.")
        except ValueError:
            return overlays(text)
        passages = []
        for hostname, path, whole, witness in self.scopes:
            if host == hostname and (address.path.startswith(path) if whole else address.path == path):
                if witness:
                    passages.extend((m.start(), m.end()) for m in re.finditer(re.escape(witness), text))
                    continue
                return {"verified_translated_source": [(0, len(text))]}
        result = overlays(text, url)
        if passages:
            result["verified_translated_passage"] = passages
        return result
