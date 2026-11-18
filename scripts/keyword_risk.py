"""Measure repeated-word and local-coherence evidence for page-level selection trials."""

import re
from collections import Counter, defaultdict
from dataclasses import dataclass


TERM = re.compile(r"[一-龥々]{2,}|[ァ-ヶ][ァ-ヶー]{1,}|[A-Za-z][A-Za-z0-9-]{1,}")
QUERY_PAIR = re.compile(r"([一-龥々ァ-ヶー]{2,})[ 　]([一-龥々ァ-ヶー]{2,})(?=[がはをにでもとのか])")
HIRAGANA = re.compile(r"[ぁ-ゖ]")


@dataclass(frozen=True)
class RiskEvidence:
    sentences: int
    concentrated: float
    neighboring_overlap: float
    query_slots: float

    def warrants_review(self):
        # Ordinary documentation, markets, or reports can also have these
        # properties. The candidate policy measures the cost of omitting them.
        return ((self.sentences >= 20 and self.query_slots > 0.12) or
                (self.sentences >= 90 and self.concentrated > 0.28
                 and self.neighboring_overlap < 0.12))


def assess(texts):
    """Measure recurrence and continuity on a single page's privacy-screened texts.

    Each entry is an original candidate string, in source order. Only fractions,
    never the page's actual words, are returned. None means insufficient evidence.
    """
    lines = [s for s in texts if 12 <= len(s) < 360 and len(HIRAGANA.findall(s)) >= 4]
    n = len(lines)
    if n < 12:
        return None
    words = [TERM.findall(s) for s in lines]
    frequency = Counter(w for line in words for w in set(line))
    # A lexical tie at the 12th rank is resolved by the surface form. Python
    # randomizes set iteration between processes, so a plain most_common call
    # on sets is unsuitable for a replayable score.
    ordered = sorted(frequency.items(), key=lambda item: (-item[1], item[0]))
    common = {w for w, df in ordered[:12] if df >= max(4, n * 0.06)}
    if not common:
        return None
    concentrated = sum(sum(w in common for w in line) >= 2 for line in words)
    residual = [set(line) - common for line in words]
    neighboring_overlap = sum(bool(a & b) for a, b in zip(residual, residual[1:]))
    # Multiple right-hand fillers of the same recurring embedded, spaced
    # Japanese phrase are stronger evidence than an isolated space.
    pairs = [set(QUERY_PAIR.findall(s)) for s in lines]
    suffixes = defaultdict(set)
    for line in pairs:
        for left, right in line:
            suffixes[left].add(right)
    query_slots = sum(any(len(suffixes[left]) >= 3 for left, _ in line) for line in pairs)
    return RiskEvidence(n, round(concentrated / n, 3), round(neighboring_overlap / (n - 1), 3),
                        round(query_slots / n, 3))
