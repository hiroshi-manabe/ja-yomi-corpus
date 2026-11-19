"""Use all source passages for campaign matching and Japanese language-model scoring."""
import hashlib
from pathlib import Path
import unicodedata

import numpy as np

import campaign_matcher
import fluency_gate
from passage_methods import source_fragments
from projected_lm import ProjectedModel
from semantic_prefilter import SeedPrefilter
import semantic_spam_study as semantic


def campaign_windows(parts):
    """Use the original adjacent-pair layout and deterministic 24-window bound."""
    windows = []
    pending = None
    for part in parts:
        surface = unicodedata.normalize("NFKC", part.text)
        if not 16 <= len(surface) <= 280 or semantic.LAYOUT.search(surface):
            if pending is not None:
                windows.append(pending)
                pending = None
        elif pending is None:
            pending = surface
        else:
            windows.append(pending + " " + surface)
            pending = None
    if pending is not None:
        windows.append(pending)
    if len(windows) <= 24:
        return windows
    starts = np.linspace(0, len(windows)-2, 12, dtype=int)
    return [windows[i] for i in sorted({j for k in starts for j in (k, k+1)})]


REFERENCE_DIGEST = "d2626134fde7a28a9a4e7be72e49966f30bdb045cab2f9cde305ee47faf053e4"


def reference_digest(references):
    from selection_manifest import canonical
    rows = [[row, hashlib.sha256(text.encode()).hexdigest()] for row, text in sorted(references.items())]
    return hashlib.sha256(canonical(rows)).hexdigest()


class Campaigns:
    def __init__(self, directory, references):
        if references is None:
            references = semantic.load_sources(campaign_matcher.REFERENCES)
        if set(references) != set(campaign_matcher.REFERENCES) or reference_digest(references) != REFERENCE_DIGEST:
            raise ValueError("Supply the six registered FineWeb2 campaign references")
        seeds = {row: campaign_windows(source_fragments(text)) for row, text in references.items()}
        self.shortlist = SeedPrefilter(seeds, width=6)
        self.encoder = semantic.Encoder(Path(directory))
        self.vectors = {row: self.encoder.encode(windows) for row, windows in seeds.items()}

    def matches(self, text, parts):
        wanted = [row for row, n in self.shortlist.evidence(text).items() if n >= campaign_matcher.REQUIRED_WINDOWS]
        if not wanted:
            return False
        windows = campaign_windows(parts)
        if len(windows) < campaign_matcher.REQUIRED_WINDOWS:
            return False
        vectors = self.encoder.encode(windows)
        return any(semantic.matched_three(vectors, self.vectors[row]) >= campaign_matcher.MINIMUM_SCORE
                   for row in wanted)


def fluency_lines(parts):
    result = []
    for i, part in enumerate(parts):
        text = unicodedata.normalize("NFKC", part.text)
        if 12 <= len(text) <= 240 and len(fluency_gate.HIRAGANA.findall(text)) >= 4 and not fluency_gate.FORMAT.search(text):
            result.append((i, text))
    return result


class Fluency:
    def __init__(self, directory):
        from collect_precision_nospin import disable_spinning
        model = ProjectedModel(directory)
        disable_spinning(model, directory)
        self.scorer = fluency_gate.Gate(model)

    def flags(self, parts):
        lines = fluency_lines(parts)
        if len(lines) < 3 or len(fluency_gate.eligible_pairs(lines)) < 2:
            return False
        params = fluency_gate.parameters()
        values = fluency_gate.structured(lines)
        scales = params["scales"]
        repeat = max((round(values[k], 5) - scales[k][0]) / scales[k][1]
                     for k in ("repeat_top_within", "two_top", "top_coverage"))
        if repeat <= params["cutoff"]:
            return False
        score = self.scorer.score(lines)
        return score is not None and fluency_gate.decision(score)
