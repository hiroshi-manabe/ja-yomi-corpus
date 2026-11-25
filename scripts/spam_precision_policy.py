"""Evidence for recovering usable prose from the publisher-screen rejections."""

from collections import Counter
import hashlib
from pathlib import Path
import re
from urllib.parse import unquote, urlsplit

from spam_coverage_gate import ACTION, PROMOTION, mismatched_locality
from word_salad_filter import normalize


DENSE_CATALOG = re.compile(r"商品の状態|出品者負担|発送までの日数|発送元の地域|"
                           r"商品レビューを行ってください|メルカリ安心への取り組み|"
                           r"商品コード|商品番号|商品画像|メーカー品番|販売価格|税込|送料無料")
MARKET_SCAFFOLD = re.compile(r"(?im)^Reviews:|メルカリ安心への取り組み|Amazon\s*カスタマー|"
                             r"\b[\w-]{2,}\.(?:html?|php)[,、]|\|[a-z0-9]{11,}\||"
                             r"ランキング上位商品\s*↑|\bb\s*y\s*楽\s*天|\|¥[\d,]+\|")
MIXED_SNIPPETS = re.compile(r"(?im)\bRated\s+(?:\d+/\d+|\d+(?:\.\d+)?)\s+based on|"
                            r"\bcustomer reviews\b|\b\d{4}/\d{2}/\d{2}\s*[·・]|"
                            r"专题摘要[:：]|图文专题|\d{1,2}月\d{1,2}日ランキング上位商品|[。！？] ?[.・•](?= |\n)")
TEMPLATE_PHRASE = re.compile(r"豊富な決済方法|[\wぁ-んァ-ヶ一-龯]{2,12}に関連して素直な見識を言えば|"
                             r"体験談の知られていない新しい話|優良なアルバイト求人サイト|"
                             r"アルバイトの時間外にする|(?:初めて|これから).{0,22}20代の女の子だったり|"
                             r"ネットを通じて査定依頼が簡単|売却好機|査定を成功させる場合の重要")
CORRUPTED_PROSE = re.compile(r"母体次女|一丸父親|髪の毛を生やす「髪を生やす細胞」|"
                             r"髪に有効な成分を含んだ商品を有効活用|"
                             r"生活環境に調整して|縦横無尽に処置|"
                             r"ハードセールがあり[、, ]*ハードセールがあります|"
                             r"鉱山の暗号通貨マルウェア|美容化粧品を使っての保湿を開始|"
                             r"売り払いをおこなう機|買取を集約して高額情報|人々が私を知っているかどうかは私は|"
                             r"可能なだけ住んでいる地域から離れてる|パソコンにウィルスが入り込んでデスクトップ上に")
LOCATION_PATH = re.compile(r"(?:北海道|東京都|(?:京都|大阪)府|[一-龯]{2,4}県)/[一-龯ぁ-ゖァ-ヶ々]{2,18}[市区町村]")
SYNTHETIC_PATH = re.compile(r"^/(?:[a-z]{6,23}/)?[a-z]{5,24}\d{4,}\.(?:s?html?|php)$", re.I)
SYNTHETIC_HOST = re.compile(r"(?:\.(?:web\.app|firebaseapp\.com|somee\.com|x0\.com|xrea\.com)|"
                            r"^xn--[a-z0-9-]{5,}\.(?:xyz|info|jpn\.org))$")
PITCH_RUN = re.compile(r"ランキング|最安|体験談|今すぐ|無料|登録|相場|公式サイト|お試し|見積|"
                       r"クリニック|特典|キャッシュバック|査定|安い|おすすめ|紹介所|効果|お金|審査")
FIRSTHAND = re.compile(r"(?m)^[^。\n]{0,30}(?:わたし|私[はがの]|僕[はがの]|昨日|先日|我が家|"
                       r"筆者|記者|執筆|取材|撮影|自治体|当店|本校|会場|当地|当院|同校)")
DAMAGED = re.compile(r"�|[。！？][ \t]*[.]{1,2}(?=[\s\u3000]|$)|のの(?=[はをが])|[ぁ-ゖ]をを|"
                     r"ですです|ますます[。！？]|(?:\|\|.*){4}")
CONVERSION_SUBJECT = re.compile(r"一括査定|任意整理|チャットレディ|会員登録|育毛サプリ|出会いアプリ|"
                                r"オンラインカジノ|バイナリーオプション")
SHUFFLED_CATALOG = re.compile(r"税込[^\n]{0,18}円|最安価格|出品したて|送料無料|ポイント|商品コード")


def risk_signals(text, url):
    """Return overlapping, observable signs that justify retaining a soft rejection."""
    value = normalize(text)
    head = value[:680]
    try:
        address = urlsplit(url)
        host = address.hostname or ""
        path = unquote(address.path)
    except ValueError:
        return {"invalid_source": 8}
    pitch = len(set(PITCH_RUN.findall(value)))
    attributed = FIRSTHAND.search(value)
    bulk_host = SYNTHETIC_HOST.search(host)
    conversion = CONVERSION_SUBJECT.search(value)
    risks = {}
    if TEMPLATE_PHRASE.search(value):
        risks["reworded_promotional_template"] = 5
    if CORRUPTED_PROSE.search(value):
        risks["corroborated_corrupt_wording"] = 6
    catalog = len(set(DENSE_CATALOG.findall(value)))
    if MARKET_SCAFFOLD.search(head):
        risks["synthetic_marketplace_scaffold"] = 5
    if catalog >= 4 and (SYNTHETIC_PATH.search(path) or "｜" in text[:250]):
        risks["marketplace_fields_on_generated_route"] = 5
    snippet_hits = len(MIXED_SNIPPETS.findall(value))
    if snippet_hits >= 2 or snippet_hits and len(DAMAGED.findall(value)) >= 2:
        risks["scraped_snippet_assembly"] = 5
    if LOCATION_PATH.search(path) and (pitch >= 4 or conversion):
        risks["regional_sales_route"] = 4
    if pitch >= 3 and mismatched_locality(value, url):
        risks["unmatched_regional_slots"] = 4
    if SYNTHETIC_PATH.search(path) and (pitch >= 2 or catalog or snippet_hits):
        risks["keyword_listing_on_generated_route"] = 4
    if bulk_host and (pitch >= 2 or snippet_hits or catalog or conversion):
        risks["promotion_on_bulk_hosting"] = 3
    if bulk_host and not attributed:
        risks["unattributed_bulk_hosting"] = 2
    if conversion and pitch >= 3:
        risks["conversion_page"] = 2
    if SHUFFLED_CATALOG.search(head[:260]) and (snippet_hits or len(set(SHUFFLED_CATALOG.findall(value))) >= 4):
        risks["scraped_catalog_head"] = 2
    if pitch >= 5 and len(DAMAGED.findall(value)) >= 2:
        risks["corrupt_promotion"] = 4
    if (value.count("。") >= 8 and len(set(PROMOTION.findall(value))) >= 5
            and len(set(ACTION.findall(value))) >= 4):
        risks["dense_conversion_prompts"] = 2
    if not attributed:
        risks["no_attributed_context"] = 1
    repeated = Counter(s.strip() for s in value.splitlines() if len(s.strip()) >= 28)
    if len([n for n in repeated.values() if n >= 2]) >= 2 and pitch >= 3:
        risks["repeated_promotional_paragraphs"] = 3
    if not path.strip("/") and pitch >= 3 and not attributed:
        risks["unattributed_promotional_homepage"] = 2
    return risks


class SourceRecovery:
    """Relax only the publisher rejection while preserving independent spam checks."""

    def __init__(self, minimum_risk):
        if type(minimum_risk) is not int or minimum_risk < 1:
            raise ValueError("Minimum spam risk must be a positive integer")
        self.minimum_risk = minimum_risk

    def accepts(self, record):
        return sum(risk_signals(record["text"], record["url"]).values()) < self.minimum_risk

    def receipt(self):
        return {
            "minimum_risk": self.minimum_risk,
            "sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        }
