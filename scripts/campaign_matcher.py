"""Corroborate several lexical matches to a reviewed campaign with independent semantic windows."""

from importlib.metadata import version

from semantic_prefilter import SeedPrefilter
from semantic_spam_study import Encoder, LOAN_SEED, MODEL_SHA, TOKENIZER_SHA, load_sources, matched_three, windows
from spun_text import SEED_ROWS


REQUIRED_WINDOWS = 3
MINIMUM_SCORE = .90
REFERENCES = (*SEED_ROWS, LOAN_SEED)


def settings():
    return {"source_rows": list(REFERENCES), "anchor_characters":6, "required_windows":REQUIRED_WINDOWS,
            "minimum_cosine":MINIMUM_SCORE, "tokenizer_sha256":TOKENIZER_SHA, "model_sha256":MODEL_SHA,
            "libraries":{name:version(name) for name in ("numpy","onnxruntime","tokenizers","ahocorasick-rs")}}


class CampaignMatcher:
    def __init__(self, model_directory):
        seeds = {row:[w[2] for w in windows(text)] for row,text in load_sources(REFERENCES).items()}
        self.shortlist = SeedPrefilter(seeds,width=6)
        self.encoder = Encoder(model_directory)
        self.vectors = {row:self.encoder.encode(texts) for row,texts in seeds.items()}

    def matches(self, text):
        candidates = [r for r,n in self.shortlist.evidence(text).items() if n >= REQUIRED_WINDOWS]
        if not candidates:
            return False
        surfaces = [w[2] for w in windows(text)]
        if len(surfaces) < REQUIRED_WINDOWS:
            return False
        vectors = self.encoder.encode(surfaces)
        return any(matched_three(vectors, self.vectors[row]) >= MINIMUM_SCORE for row in candidates)
