"""Score candidate pages using lexical features and coherence across distant clauses."""

from collections import Counter, defaultdict
from hashlib import sha256
from itertools import chain
import json
from pathlib import Path
import random
import re

from spam_recall_model import context
from word_salad_filter import normalize


NUMBER = re.compile(r"\d+")
SEAM = (
    re.compile(r"^[ \t・→>▶-]*(?:参考|出典|商品|質[問疑]|最近の投稿|出品|引用|続き|関連|更新|\d{2,})", re.M),
    re.compile(r"[。！？]\s*\d{1,2}\b"),
    re.compile(r"「[ \t]*」|『[ \t]*』|(?<![\w_])__\d{1,3},\d{3,6}\b"),
    re.compile(r"【[^\n】]{4,65}】|\[[^\n\]]{4,65}\]|<[^\n>]{3,50}>"),
    re.compile(r"(?m)^(?:[>＞↓]+\s*|(?:[\w-]+ ){7,})"),
)
WORD = re.compile(r"[一-龯々]{2,}|[ァ-ヺー]{3,}|[a-zA-Z]{3,}")
CLAUSE = re.compile(r"(?m)[^。！？!?\r\n]{16,220}(?:[。！？!?]|$)")
QUANTILES = (0, .25, .5, .75, 1)


def parts(text):
    import numpy as np

    clauses = [match[0].strip() for match in CLAUSE.finditer(text) if len(match[0].strip()) >= 15]
    if len(clauses) < 3:
        middle = len(text) // 2
        return [text[:225], text[middle:middle + 225], text[-225:]]
    chosen = np.linspace(0, len(clauses) - 1, min(10, len(clauses)), dtype=int)
    return [clauses[index] for index in chosen]


def embedding_summary(vectors):
    import numpy as np

    similarity = vectors @ vectors.T
    adjacent = similarity.diagonal(1)
    all_pairs = similarity[np.triu_indices(len(vectors), 1)]
    return [float(np.quantile(scores, q)) for scores in (adjacent, all_pairs)
            for q in (0, .125, .25, .5, .75, .9, 1)] + [
        float((adjacent < -.05).mean()), float((adjacent < .15).mean()),
        float((adjacent < .3).mean()), float((all_pairs < .15).mean()),
        float(similarity[0, 1:].mean()), float(similarity[-1, :-1].mean()),
    ]


def lexical_layout(record, start, end):
    import numpy as np

    text = normalize(record["text"])
    lexical, counts = context(record, start, end)
    chunks = parts(text)
    counts.extend(len(pattern.findall(text)) for pattern in SEAM)
    words = [set(WORD.findall(chunk)) for chunk in chunks]
    overlap = [len(a & b) / max(1, len(a | b)) for a, b in zip(words, words[1:])]
    counts.extend(np.quantile(overlap, QUANTILES))
    title_words = frozenset(WORD.findall(text[:170]))
    title_overlap = [len(title_words & chunk) / max(1, len(title_words | chunk)) for chunk in words]
    counts.extend(np.quantile(title_overlap, QUANTILES))
    leading_terms = {word for word, count in Counter(WORD.findall(text)).most_common(6) if count >= 3}
    masked = [WORD.sub(lambda m: "対象" if m[0] in leading_terms else m[0], chunk) for chunk in chunks]
    return NUMBER.sub("0", lexical), counts, chunks, masked


def document_features(candidates, encoder):
    import numpy as np

    prepared = [lexical_layout(record, start, end) for _, start, end, _, record in candidates]
    distinct = list(dict.fromkeys(chain.from_iterable((*chunks, *masked)
                                                      for _, _, chunks, masked in prepared)))
    embeddings = dict(zip(distinct, encoder.encode(distinct), strict=True))
    for _, counts, chunks, masked in prepared:
        for group in (chunks, masked):
            counts.extend(embedding_summary(np.asarray([embeddings[chunk] for chunk in group])))
    return [(lexical, counts) for lexical, counts, _, _ in prepared]


class DocumentReview:
    BATCH_SIZE = 100

    def __init__(self, classifier, model_dir, *, layout, joint, center_seed=88313):
        from joblib import load

        self.path = Path(classifier)
        self.model_dir = Path(model_dir)
        self.vectorizer, self.lexical, self.layout = load(self.path)
        if (any(type(value) not in (int, float) or not 0 < value <= 1 for value in (layout, joint))
                or type(center_seed) is not int):
            raise ValueError("Document review needs valid thresholds and an integer center seed")
        self.layout_cutoff = layout
        self.joint_cutoff = joint
        self.center_seed = center_seed
        self.encoder = None

    @classmethod
    def from_config(cls, path, model_dir):
        path = Path(path)
        config = json.loads(path.read_bytes())
        if not isinstance(config, dict) or not isinstance(config.get("classifier"), str):
            raise ValueError("Document review needs a local classifier path")
        return cls(path.parent / config["classifier"], model_dir, layout=config.get("layout"),
                   joint=config.get("joint"), center_seed=config.get("center_seed", 88313))

    def scores(self, candidates):
        from semantic_spam_study import Encoder

        if not candidates:
            return []
        if self.encoder is None:
            self.encoder = Encoder(self.model_dir / "ruri-v3-30m")
        size = self.BATCH_SIZE
        prepared = [features for start in range(0, len(candidates), size)
                    for features in document_features(candidates[start:start + size], self.encoder)]
        return self.probabilities(prepared)

    def probabilities(self, prepared):
        import numpy as np

        if not prepared:
            return []
        lexical = self.vectorizer.transform([features[0] for features in prepared])
        dense = np.asarray([features[1] for features in prepared])
        return list(zip(self.lexical.predict_proba(lexical)[:, 1],
                        self.layout.predict_proba(dense)[:, 1], strict=True))

    def matches(self, scores):
        lexical, layout = scores
        return layout >= self.layout_cutoff or (lexical + layout) / 2 >= self.joint_cutoff

    def centers(self, pool):
        pages = defaultdict(list)
        for entry in pool:
            pages[entry[0]].append(entry)
        rng = random.Random(self.center_seed)
        return [rng.choice(sorted(pages[row], key=lambda item: item[1:3])) for row in sorted(pages)]

    def flagged_pages(self, pool):
        centers = self.centers(pool)
        return {center[0] for center, scores in zip(centers, self.scores(centers), strict=True)
                if self.matches(scores)}

    def receipt(self):
        return {"layout": self.layout_cutoff, "joint": self.joint_cutoff, "center_seed": self.center_seed,
                "classifier_sha256": sha256(self.path.read_bytes()).hexdigest(),
                "features_sha256": sha256(Path(__file__).read_bytes()).hexdigest()}
