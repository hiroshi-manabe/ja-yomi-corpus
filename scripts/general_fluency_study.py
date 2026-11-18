"""Test a Japanese causal LM and lexical recurrence on whole-source quality. No text is saved."""

from collections import Counter
from pathlib import Path
import numpy as np
from fluency_gate import LanguageModel, passages, structured, MODEL_REVISION, MODEL_SHA, TOKENIZER_SHA


def measure(text, model):
    lines = passages(text)
    if len(lines) < 3:
        return None
    # A missing original neighbor breaks the pair, including gaps caused by privacy screening.
    indices = dict(lines)
    positions = [j for j, (i, _) in enumerate(lines) if i - 1 in indices]
    if len(positions) < 2:
        return None
    if len(positions) > 9:
        positions = [positions[j] for j in np.linspace(0, len(positions) - 1, 9, dtype=int)]
    ids = [model.tokenizer.encode(s, add_special_tokens=False).ids for _, s in lines]
    counts = Counter(t for sentence in ids for t in set(sentence) if model.content[t])
    common = {t for t, n in sorted(counts.items(), key=lambda item: (-item[1], item[0]))[:8] if n >= 3}
    seqs = []
    records = []
    for j in positions:
        current = ids[j][:60]
        current = current[1:] if current and model.tokenizer.id_to_token(current[0]) == "▁" else current
        if len(current) < 3:
            continue
        prev = ids[j - 1][-28:]
        other = ids[(j + len(lines) // 2) % len(lines)][-28:]
        records.append((current, len(prev), len(other)))
        seqs.extend([[model.bos] + prev + current, [model.bos] + other + current])
    if len(records) < 2:
        return None
    all_losses = model.losses(seqs)
    avg = []
    grammar = []
    after_common = []
    delta = []
    for j, (center, n, m) in enumerate(records):
        actual = all_losses[2 * j][n:]
        foil = all_losses[2 * j + 1][m:]
        g = model.grammar[center]
        avg.append(float(np.mean(actual)))
        if g.any():
            grammar.append(float(actual[g].mean()))
        common_mask = np.array([k > 0 and center[k - 1] in common and g[k] for k in range(len(center))])
        if common_mask.any():
            after_common.extend(actual[common_mask].tolist())
        delta.append(float((foil[:8] - actual[:8]).mean()))
    values = structured(lines)
    values.update(
        lines=len(lines),
        sampled=len(records),
        mean=float(np.mean(avg)),
        high=float(np.quantile(avg, 0.75)),
        grammar=float(np.median(grammar)) if grammar else 0,
        after_common=float(np.mean(after_common)) if after_common else 0,
        adjacency=float(np.median(delta)),
    )
    return {k: round(v, 5) if isinstance(v, float) else v for k, v in values.items()}


RISK_DIRECTIONS = {
    "high": 1,
    "grammar": 1,
    "after_common": 1,
    "adjacency": -1,
    "repeat_top_within": 1,
    "two_top": 1,
    "top_coverage": 1,
}
RULES = ("token_surprise", "weak_adjacency", "repeat", "grammatical_and_repeat", "adjacency_and_repeat")


def risks(record, scales):
    z = {k: (record[k] - median) * RISK_DIRECTIONS[k] / width for k, (median, width) in scales.items()}
    repetition = max(z["repeat_top_within"], z["two_top"], z["top_coverage"])
    grammar = max(z["grammar"], z["after_common"])
    return {
        "token_surprise": z["high"],
        "weak_adjacency": z["adjacency"],
        "repeat": repetition,
        "grammatical_and_repeat": min(grammar, repetition),
        "adjacency_and_repeat": min(z["adjacency"], repetition),
    }


def calibrate(records):
    records = [row for row in records if row]
    scales = {}
    for k in RISK_DIRECTIONS:
        v = [r[k] for r in records]
        low, median, high = np.quantile(v, [0.25, 0.5, 0.75])
        scales[k] = (float(median), max(0.10, float(high - low)))
    all_scores = [risks(r, scales) for r in records]
    # Freeze the cutoff using genuine same-topic controls only, before the new
    # families are scored. Strict greater-than makes the calibration max explicit.
    return {
        "scales": scales,
        "thresholds": {
            name: {
                q: float(np.quantile([row[name] for row in all_scores], fraction))
                for q, fraction in [("q90", 0.9), ("max", 1.0)]
            }
            for name in RULES
        },
    }


def alert_mask(record, calibration):
    if record is None:
        return {name: dict.fromkeys(("q90", "max"), False) for name in RULES}
    scores = risks(record, calibration["scales"])
    return {
        name: {q: scores[name] > threshold for q, threshold in levels.items()}
        for name, levels in calibration["thresholds"].items()
    }


def counts(records, calibration):
    rows = list(records)
    flags = [alert_mask(r, calibration) for r in rows]
    return {
        "population": len(rows),
        "scorable": sum(r is not None for r in rows),
        "alerts": {
            name: {q: sum(int(v[name][q]) for v in flags) for q in ("q90", "max")} for name in RULES
        },
    }


def prefilter(text, calibration, level):
    """Necessary lexical condition for adjacency_and_repeat; avoids unnecessary LM calls."""
    lines = passages(text)
    if len(lines) < 3 or sum(1 for a, b in zip(lines, lines[1:]) if b[0] == a[0] + 1) < 2:
        return False
    record = structured(lines)
    scale = calibration["scales"]
    score = max(
        (round(record[k], 5) - scale[k][0]) / scale[k][1]
        for k in ("repeat_top_within", "two_top", "top_coverage")
    )
    return score > calibration["thresholds"]["adjacency_and_repeat"][level]


def historical_trial(directory):
    import time
    from semantic_spam_study import panels, load_sources
    from source_qualification import qualifies_source
    from personal_source_review import needs_personal_source_review
    from youth_source_review import needs_youth_privacy_review

    benchmark = panels()
    rows = {row for group in benchmark.values() for row in group}
    data = load_sources(rows | {6691493, 12404078})
    model = LanguageModel(directory)
    start = time.monotonic()

    def assess_source(text):
        if (
            not qualifies_source(text)
            or needs_personal_source_review(text)
            or needs_youth_privacy_review(text)
        ):
            return None
        return measure(text, model)

    measured = {r: assess_source(data[r]) for r in sorted(rows)}
    calibration = calibrate([measured[r] for r in benchmark["coherent_same_topic"]])
    return {
        "model_revision": MODEL_REVISION,
        "model_sha256": MODEL_SHA,
        "tokenizer_sha256": TOKENIZER_SHA,
        "calibration": calibration,
        "historical": {
            name: counts([measured[r] for r in group], calibration) for name, group in benchmark.items()
        },
        "public_keyword_mixture": alert_mask(measure(data[6691493], model), calibration),
        "public_supplier_translation": alert_mask(measure(data[12404078], model), calibration),
        "seconds": round(time.monotonic() - start, 3),
    }


if __name__ == "__main__":
    import argparse
    import json

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model-directory", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(historical_trial(args.model_directory), ensure_ascii=False, indent=2))
