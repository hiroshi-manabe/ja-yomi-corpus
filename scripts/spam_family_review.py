"""Independent review scorers for samples showing evidence of a known spam family."""

from collections import defaultdict
import hashlib
import json
from pathlib import Path
import re
from urllib.parse import unquote, urlsplit

from spam_regional_specialist import regional_route
from spam_recall_model import RecallModel, context, matrix, score
from word_salad_filter import normalize


FAMILY_VERSION = 2
FAMILY_TERMS = {
    "catalog": re.compile(r"送料無料|商品情報|未使用|メーカー|サイズ|発送|在庫|レビュー|ヤフオク|メルカリ|"
                          r"商品名|送料込み|販売価格|通販|Amazon カスタマー|商品一覧|商品詳細|定価|購入|価格比較|"
                          r"販売店|製品情報|\d{3,}円"),
    "locality": re.compile(r"買取|出会い|任意整理|借入|脱毛|美容液|発毛|求人|金額|無料査定|"
                           r"水素水|外壁塗装|口コミ|債務整理|相場|店舗|エリア|豊胸|見積もり|全国対応"),
    "source_join": re.compile(r"閲覧数|回答数|Duration:|関連記事|ダウンロード|©|SiteMap|"
                              r"検索結果|ランキング|PDF|一覧|動画|情報を検索|Model\n20|参照|投稿|コメント|"
                              r"ニュース|YouTube|放送|[\d,]+件|[\d,]+円|20\d\d/"),
    "affiliate": re.compile(r"最安値|公式サイト|無料登録|効果と評価|体験談|口コミ|キャンペーン|"
                             r"購入者|サポート|初回|おすすめ|出会い系|収益|お得|脱毛|副業|ブログでの評価|"
                             r"リンク先|無料で|情報を検索|お勧め|人気|効果|詳しく|申し込|広告|体験|"
                             r"無料視聴|無料配信|レンタルDVD|タダ視聴|公式ホームページ|求人サイト"),
    "rewrite": re.compile(r"美容液|セラミド|成分|乾燥肌|シワ|ダイエット|抜け毛|発毛|バスト|更に|"
                           r"ご存じ|多くの|借金|効能|そもそも|悩み|過失|目の当たり|ことができるよう|"
                           r"成長|栄養|改善|体重|影響|女性|筋肉|効果|使用|健康|現実|判断|"
                           r"自己破産|任意整理|強制執行|免責|差押|返済|キャッシング|債務者|審査"),
}
GENERATED = re.compile(r"/[a-z]{3,28}\d{3,}|/[A-Za-z0-9_-]{14,}\.?html?|\.php(?:/|$)|"
                       r"/(?:id-|archives/|category/)?\d{3,}/?$|/[a-z0-9]{8,14}/?$|"
                       r"/cate_[a-z0-9]+/cont_[a-z0-9]+/|/page_id=\d+")
LOCAL_ROUTE = re.compile(r"(?:[一-龯々]{2,15}(?:県|市|町|区|村)(?:で|にて|にお住まい|/)|"
                         r"都道府県|市町村|/seikan/|/oppaipub/|^[一-龯々]+ [^\n]{6,30}求人)")
DIARY_GRAFT = re.compile(r"\[PR\]|<a href=|情報を検索|キーワード|表示しています。|詳しい方が")
MOVING_LOAN_COPY = re.compile(r"引っ越|引越|転居|新居|住民票|車庫証明")
LOAN_OR_INSURANCE = re.compile(r"借り入れ|借入|カードローン|借金|キャッシング|保険の見積もり")


def families(record):
    """Require family-specific text or route evidence before consulting a scorer."""
    text = normalize(record["text"])
    try:
        url = urlsplit(record["url"])
        path = unquote(url.path)
        host = url.hostname or ""
    except ValueError:
        host = path = ""
    generated = GENERATED.search(path)
    count = {name: len(set(pattern.findall(text))) for name, pattern in FAMILY_TERMS.items()}
    result = set()
    if count["catalog"] >= 3 or count["catalog"] >= 2 and generated:
        result.add("catalog")
    if count["locality"] >= 1 and path and regional_route(record["url"]):
        result.add("locality")
    elif count["locality"] >= 2 and (LOCAL_ROUTE.search(path) or LOCAL_ROUTE.search(text[:300])):
        result.add("locality")
    if (count["source_join"] >= 3 or generated and count["source_join"] >= 1
            or len(DIARY_GRAFT.findall(text)) >= 2
            or (re.fullmatch(r"(?:www\.)?[a-z]{6,12}\.icu", host) and len(path) >= 17 and "-" in path)
            or len(set(MOVING_LOAN_COPY.findall(text))) >= 3 and LOAN_OR_INSURANCE.search(text)):
        result.add("source_join")
    if count["affiliate"] >= 3 or count["affiliate"] >= 2 and (count["locality"] >= 2 or generated):
        result.add("affiliate")
    if count["rewrite"] >= 3 or count["rewrite"] >= 2 and (generated or count["affiliate"] >= 2):
        result.add("rewrite")
    return result


class FamilyReview:
    def __init__(self, path, margin=1, overrides=None, *, thresholds=None):
        from joblib import load

        self.path = Path(path)
        version, self.models = load(self.path)
        if version != FAMILY_VERSION or not self.models.keys() <= FAMILY_TERMS.keys() or not 0 < margin <= 1:
            raise ValueError("Unsupported family scorer")
        self.margin = margin
        self.overrides = dict(overrides or {})
        self.thresholds = dict(thresholds or {})
        if not self.thresholds.keys() <= self.models.keys() or any(
                type(value) not in (int, float) or not 0 < value <= 1
                for value in self.thresholds.values()):
            raise ValueError("Absolute thresholds require a fitted family and a value in (0, 1]")
        if not self.overrides.keys() <= self.models.keys() or any(
                not 0 < value <= 1 for value in self.overrides.values()):
            raise ValueError("Family threshold overrides require a fitted family and a factor in (0, 1]")

    @classmethod
    def from_config(cls, path):
        """Load a local model with an explicit blocking threshold for every family."""
        path = Path(path)
        config = json.loads(path.read_bytes())
        if (not isinstance(config, dict) or not isinstance(config.get("model"), str)
                or not isinstance(config.get("thresholds"), dict)):
            raise ValueError("Spam-family config needs a model path and blocking thresholds")
        model = cls(path.parent / config["model"], thresholds=config["thresholds"])
        if model.thresholds.keys() != model.models.keys():
            raise ValueError("Spam-family config needs a threshold for every fitted family")
        return model

    @staticmethod
    def applies(record):
        return bool(families(record))

    def flags(self, pool):
        return _family_flags((self,), pool)

    def threshold(self, kind):
        return self.thresholds.get(kind, self.models[kind][0] * self.overrides.get(kind, self.margin))

    def receipt(self):
        return {"families": {kind: self.threshold(kind) for kind in self.models},
                "margin": self.margin, "overrides": self.overrides,
                "sha256": {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                           for p in (self.path, Path(__file__), Path(__file__).with_name("spam_recall_model.py"))}}


class UnroutedReview:
    """Screen candidate sentences only when none of the named families applies."""

    def __init__(self, reviewers):
        self.reviewers = tuple(reviewers)

    @classmethod
    def from_config(cls, path):
        path = Path(path)
        config = json.loads(path.read_bytes())
        if (not isinstance(config, dict) or not config or any(
                not model or type(threshold) not in (int, float) or not 0 < threshold < 1
                for model, threshold in config.items())):
            raise ValueError("Unrouted spam review needs model paths mapped to blocking thresholds")
        return cls(RecallModel(path.parent / model, threshold) for model, threshold in config.items())

    def flags(self, pool):
        by_page = {row: record for row, _, _, _, record in pool}
        unrouted = {row for row, record in by_page.items() if not families(record)}
        available = [entry for entry in pool if entry[0] in unrouted]
        flagged = set()
        for reviewer in self.reviewers:
            values = reviewer.scores([entry for entry in available if entry[:3] not in flagged])
            flagged.update(key for key, probability in values.items() if probability >= reviewer.threshold)
        return flagged

    def receipt(self):
        return {"reviewers": [reviewer.receipt() for reviewer in self.reviewers]}


def _family_flags(reviewers, pool):
    """Prepare features once per eligible context for all fitted family scorers."""
    by_kind = defaultdict(list)
    for reviewer in reviewers:
        for kind, (_, left, right) in reviewer.models.items():
            by_kind[kind].append((left, right, reviewer.threshold(kind)))
    if not by_kind:
        return {}

    indexed = defaultdict(list)
    prepared = []
    applicable_by_page = {}
    for entry in pool:
        row, start, end, _, record = entry
        if row not in applicable_by_page:
            applicable_by_page[row] = by_kind.keys() & families(record)
        applicable = applicable_by_page[row]
        if applicable:
            for kind in applicable:
                indexed[kind].append(len(prepared))
            prepared.append((entry[:3], context(record, start, end)))
    if not prepared:
        return {}

    sparse, dense = matrix([features for _, features in prepared])
    flagged = defaultdict(set)
    for kind, positions in indexed.items():
        lexical, numeric = sparse[positions], dense[positions]
        for left, right, threshold in by_kind[kind]:
            values = score(left, right, lexical, numeric)
            for i, value in zip(positions, values, strict=True):
                if value >= threshold:
                    flagged[prepared[i][0]].add(kind)
    return flagged


class FamilyReviews:
    """Combine independent scorers so each matched family is recorded once per sentence."""

    def __init__(self, reviewers):
        self.reviewers = tuple(reviewers)

    def flags(self, pool):
        return _family_flags(self.reviewers, pool)

    def receipt(self):
        return {"reviewers": [reviewer.receipt() for reviewer in self.reviewers]}
