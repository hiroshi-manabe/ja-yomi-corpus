"""Local high-recall review scoring for passages without specialist explanations."""

from collections import Counter
from functools import lru_cache
import hashlib
from pathlib import Path
import re
from urllib.parse import unquote, urlsplit

from word_salad_filter import normalize


FEATURE_VERSION = 1
try:
    from _spam_char_hash import binary_columns
except ModuleNotFoundError:
    binary_columns = None

WHITESPACE_RUN = re.compile(r"\s\s+")
NUMBER = re.compile(r"\d+")
BOUNDARY = re.compile(r"[。！？!?\r\n]")
JAPANESE = re.compile(r"[ぁ-ゖァ-ヺ一-龯々]")
SHAPES = (
    r"[ぁ-ゖ]", r"[ァ-ヺ]", r"[A-Za-z]", r"[一-龯]", r"\d", r"\S{90}",
    r"。[^。]{1,8}。", r"\w\d{6,}", r"(?m)^\|", r"。 *,", r"[!?！？]{2}",
    r"[。！？]\d+[ \t]*$", r"[。！？] *(?:入金|格安|最安|口コミ|公式)",
    r"(?i)https?://[^ \r\n]+", r"(?:です|ます|ました|でしょう)[。!?！？]",
    r"(?:しました|でした|だった|かった)[。!?！？]", r"(?:広告|出典|引用元|撮影|執筆|取材)[：:]",
)
WORDS = (" ", "\n", "、", "。", "…", "・", "-", "|", "【", "円", "購入", "評判", "紹介",
         "体験談", "料", "って", "です", "さん", "広告", "商品", "口コミ", "はこちら",
         "おすすめ", "公式", "無料", "格安", "私", "自分", "子供", "思い")


def section_features(section):
    length = max(len(section), 1)
    return tuple(section.count(word) * 1000 / length for word in WORDS) + tuple(
        len(re.findall(pattern, section)) * 1000 / length for pattern in SHAPES
    )


@lru_cache(maxsize=16)
def page_context(raw, url):
    # Consecutive spans from a document share the same URL and whole-page features.
    try:
        address = urlsplit(url)
        host, path, query = address.hostname or "", unquote(address.path), address.query
    except ValueError:
        host, path, query = "", "", ""
    text = normalize(raw)
    head, tail = text[:700], text[-550:]
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    duplicates = Counter(line for line in lines if len(line) >= 18)
    clauses = [part for part in BOUNDARY.split(text) if part.strip()]
    layout = (
        len(lines), len(clauses), len(host), len(path), len(query), path.count("/"), host.count("."),
        int(host.endswith(".jp")), int("xn--" in host),
        int(bool(re.search(r"[-_/][a-z]{3,25}\d{3,}\.", path))),
        int(bool(re.search(r"/[\d]{3,}/?$", path))), int(".php" in path),
        sum(n - 1 for n in duplicates.values()),
        sum(len(part) >= 75 for part in clauses) / max(len(clauses), 1),
        len(JAPANESE.findall(path)) / max(len(path), 1),
    )
    return (head, tail, normalize(path), layout,
            section_features(text), section_features(head), section_features(tail))


def context(record, start, end):
    raw = record["text"]
    head, tail, path, layout, whole_features, head_features, tail_features = page_context(raw, record["url"])
    local = normalize(raw[max(0, start - 430):end + 430])
    lexical = NUMBER.sub("0", "\n".join((head, local, tail, path)).lower())
    numbers = [
        len(raw), len(local), end - start, *layout[:7], start / max(len(raw), 1), *layout[7:],
        *whole_features, *section_features(local), *head_features, *tail_features,
    ]
    return lexical, numbers


def hashed_contexts(texts):
    if binary_columns is None:
        from sklearn.feature_extraction.text import HashingVectorizer

        vectorizer = HashingVectorizer(analyzer="char", ngram_range=(2, 5), n_features=2**17,
                                       binary=True, lowercase=False, alternate_sign=False)
        return vectorizer.transform(texts)

    from numpy import frombuffer, int32, ones
    from scipy.sparse import csr_matrix
    from sklearn.preprocessing import normalize as normalize_rows

    text_rows = tuple(WHITESPACE_RUN.sub(" ", text) for text in texts)
    indices, indptr = (frombuffer(buffer, dtype=int32) for buffer in binary_columns(text_rows))
    sparse = csr_matrix((ones(len(indices)), indices, indptr), shape=(len(text_rows), 2**17))
    return normalize_rows(sparse, copy=False)


def matrix(examples):
    from numpy import asarray

    lexical, numeric = zip(*examples, strict=True)
    positions = {text: i for i, text in enumerate(dict.fromkeys(lexical))}
    sparse = hashed_contexts(positions)
    return sparse[[positions[text] for text in lexical]], asarray(numeric)


def score(left, right, sparse, dense):
    return (left.predict_proba(sparse)[:, 1] + right.predict_proba(dense)[:, 1]) / 2


class RecallModel:
    """Load a locally trained review scorer with a frozen decision threshold."""

    def __init__(self, path, threshold=None):
        from joblib import load

        self.path = Path(path)
        version, self.threshold, self.left, self.right = load(self.path)
        if threshold is not None:
            self.threshold = threshold
        if version != FEATURE_VERSION or not 0 < self.threshold < 1:
            raise ValueError("Unsupported recall model or threshold")

    def scores(self, pool):
        if not pool:
            return {}
        prepared = [context(record, start, end) for _, start, end, _, record in pool]
        sparse, dense = matrix(prepared)
        return {(row, start, end): float(probability)
                for (row, start, end, _, _), probability in zip(
                    pool, score(self.left, self.right, sparse, dense), strict=True)}

    def receipt(self):
        paths = (self.path, Path(__file__))
        return {"threshold": self.threshold, "features": FEATURE_VERSION,
                "sha256": {path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in paths}}
