"""Score Japanese grammatical surface patterns without a topical word list."""

import argparse
import hashlib
import io
import json
import math
import unicodedata
import zipfile
from collections import Counter, defaultdict
from functools import lru_cache
from itertools import groupby

import fineweb_pilot as pilot
import kanji_pair_pilot as pairs


@lru_cache(maxsize=8192)
def _unit(c):
    n = ord(c)
    if 0x3041 <= n <= 0x3096:
        return 1 + n - 0x3041
    if 0x30A1 <= n <= 0x30FA or c in "ー":
        return 103
    if pilot.is_kanji(c) or c in "々〇":
        return 100
    if c.isdecimal():
        return 106
    if c.isalpha():
        return 109
    if c.isspace():
        return 115
    if c in "。.":
        return 116
    if c in "、,・":
        return 117
    if c in "!?":
        return 118
    if c in "「『【([〈《":
        return 119
    if c in "」』】)]〉》":
        return 120
    return 121


def shape(text):
    """Keep hiragana. Record script and capped length for Kanji/kana/Latin/digit runs."""
    out = bytearray()
    for symbol, chars in groupby(unicodedata.normalize("NFKC", text), _unit):
        length = sum(1 for _ in chars)
        if symbol in (100, 103, 106, 109):
            out.append(symbol + min(length, 3) - 1)
        elif symbol < 100:
            out.extend([symbol] * length)
        else:
            out.append(symbol)
    return bytes(out)


class ShapeModel:
    def __init__(self, order=4):
        self.order = order
        self.counts = Counter()
        self.distributions = {}
        self.limit = None

    def observe(self, seq):
        sequence = bytes([0]) * (self.order - 1) + seq + bytes([122])
        for end in range(self.order, len(sequence) + 1):
            for n in range(1, self.order + 1):
                self.counts[sequence[end - n:end]] += 1

    def prepare(self):
        totals, types = Counter(), Counter()
        for gram, count in self.counts.items():
            totals[gram[:-1]] += count
            types[gram[:-1]] += 1
        self.distributions = {key: (totals[key], types[key]) for key in totals}
        self._bits.cache_clear()

    @lru_cache(maxsize=180000)
    def _bits(self, gram):
        probability = 1 / 128
        for n in range(1, len(gram) + 1):
            subgram = gram[-n:]
            total, types = self.distributions.get(subgram[:-1], (0, 0))
            if total:
                probability = (self.counts[subgram] + types * probability) / (total + types)
        return -math.log2(probability)

    def measure(self, seq):
        if not seq:
            return 0
        sequence = bytes([0]) * (self.order - 1) + seq + bytes([122])
        score = sum(self._bits(sequence[i:i + self.order]) for i in range(len(seq) + 1))
        return score / (len(seq) + 1)

    def save(self, path):
        # Only script/length classes and short kana-grammar patterns are stored.
        with open(path, "w", encoding="ascii") as f:
            json.dump({"order": self.order, "threshold": self.limit, "counts": [
                [key.hex(), count] for key, count in sorted(self.counts.items())]}, f, separators=(",", ":"))

    @classmethod
    def load(cls, path):
        with open(path, encoding="ascii") as f:
            obj = json.load(f)
        model = cls(obj["order"])
        model.counts = Counter({bytes.fromhex(k): v for k, v in obj["counts"]})
        model.limit = obj["threshold"]
        model.prepare()
        return model

    def source_flags(self, texts):
        """Require repeated extreme patterns, not one odd spelling or short remark.

        For an individual sentence to be flagged it must itself have >=12
        shaped symbols and score beyond the 95th calibration percentile. At
        least two other nearby substantial sentences must also exceed it.
        """
        scores = []
        for text in texts:
            seq = shape(text)
            scores.append(self.measure(seq) if len(seq) >= 12 else None)
        high = [s is not None and s > self.limit for s in scores]
        return {i for i, unusual in enumerate(high) if unusual and
                sum(high[max(i-3, 0):i+4]) >= 3}


def train_core(path):
    model = ShapeModel()
    calibration, heldout = [], defaultdict(list)
    with zipfile.ZipFile(path) as archive, archive.open("core_SUW.txt") as member:
        rows = (l.rstrip("\r\n").split("\t") for l in io.TextIOWrapper(member, encoding="utf-8"))
        for sample, group in groupby(rows, key=lambda r: (r[0], r[1])):
            text = pairs.reconstruct_sample(group)
            fold = int.from_bytes(hashlib.sha256(("\0".join(sample)).encode()).digest()[:4], "big") % 10
            for fragment in pilot.candidates(text):
                seq = shape(fragment)
                if fold > 1:
                    model.observe(seq)
                elif len(seq) >= 12:
                    (calibration if fold == 1 else heldout[sample[0]]).append(seq)
    model.prepare()
    values = sorted(model.measure(s) for s in calibration)
    model.limit = values[int(0.95 * (len(values) - 1))]
    diagnostics = {reg: {"sentences": len(v), "high": sum(model.measure(s) > model.limit for s in v)}
                   for reg, v in sorted(heldout.items())}
    return model, diagnostics


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bccwj-core", required=True)
    parser.add_argument("--output", required=True)
    opt = parser.parse_args()
    fitted, check = train_core(opt.bccwj_core)
    fitted.save(opt.output)
    print(json.dumps({"threshold": fitted.limit, "heldout": check}, indent=2))
