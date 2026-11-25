"""Train and calibrate a local review scorer on grouped, reviewed FineWeb2 draws."""

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path

from draw_spam_sentence_audit import load, source_pages
from draw_spam_precision_audit import site_host
from selection_manifest import _publish
from spam_recall_model import FEATURE_VERSION, context, matrix, score


def reviewed_contexts(inputs):
    seen = set()
    for draw_path, labels_path in inputs:
        draw = load(Path(draw_path))
        labels = load(Path(labels_path))
        cases = draw["cases"]
        if set(labels) != {str(case["index"]) for case in cases}:
            raise ValueError(f"Review must cover the complete draw: {draw_path}")
        records = {p["row"]: p["record"] for p in source_pages(
            sorted(Path(draw["frame"]).glob("scan-*.json.gz"))
        ) if "record" in p}
        for case in cases:
            verdict = labels[str(case["index"])]
            if verdict == "uncertain":
                continue
            if verdict not in {"spam", "nonspam"} or case["row"] in seen:
                raise ValueError(f"Invalid or repeated labeled case: {case['row']}")
            row, start, end = case["row"], case["start"], case["end"]
            record = records[row]
            if record["text"][start:end] != case["text"]:
                raise ValueError(f"Source offsets disagree: {row}")
            seen.add(row)
            yield context(record, start, end), int(verdict == "spam"), site_host(case["url"])


def train(inputs, output, folded_misses, margin):
    from io import BytesIO

    from joblib import dump
    import numpy as np
    from sklearn.ensemble import HistGradientBoostingClassifier
    from sklearn.linear_model import LogisticRegression
    from sklearn.model_selection import StratifiedGroupKFold

    prepared, labels, groups = zip(*reviewed_contexts(inputs), strict=True)
    y = np.asarray(labels)
    sparse, dense = matrix(prepared)
    left = LogisticRegression(C=7, class_weight="balanced", max_iter=160, solver="liblinear")
    right = HistGradientBoostingClassifier(max_iter=170, max_leaf_nodes=12, l2_regularization=2,
                                           min_samples_leaf=15, class_weight="balanced")
    heldout = np.zeros(len(y))
    for train_indices, test_indices in StratifiedGroupKFold(
            5, shuffle=True, random_state=52).split(dense, y, groups):
        left.fit(sparse[train_indices], y[train_indices])
        right.fit(dense[train_indices], y[train_indices])
        heldout[test_indices] = score(left, right, sparse[test_indices], dense[test_indices])
    positives = sorted(heldout[y == 1])
    if folded_misses >= len(positives):
        raise ValueError("Insufficient spam labels for the selected calibration setting")
    threshold = float(positives[folded_misses] * margin)
    left.fit(sparse, y)
    right.fit(dense, y)
    artifact = BytesIO()
    dump((FEATURE_VERSION, threshold, left, right), artifact, compress=3)
    payload = artifact.getvalue()
    _publish(output, payload)
    by_threshold = {}
    for cutoff in (threshold, .025, .05, .10, .15, .20, .30, .40, .50):
        by_threshold[str(cutoff)] = {
            "spam_missed": int(np.sum((y == 1) & (heldout < cutoff))),
            "nonspam_flagged": int(np.sum((y == 0) & (heldout >= cutoff))),
        }
    summary = {
        "model_sha256": hashlib.sha256(payload).hexdigest(),
        "examples": dict(Counter(labels)),
        "distinct_hosts": len(set(groups)),
        "threshold": threshold,
        "margin": margin,
        "out_of_fold": by_threshold,
        "inputs": {str(path): hashlib.sha256(Path(path).read_bytes()).hexdigest()
                   for pair in inputs for path in pair},
    }
    _publish(output.with_suffix(".json"), (json.dumps(summary, indent=2) + "\n").encode())
    print(json.dumps({k: v for k, v in summary.items() if k != "inputs"}, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", type=Path)
    parser.add_argument("--review", nargs=2, metavar=("DRAW", "LABELS"), action="append", required=True)
    parser.add_argument("--folded-misses", type=int, default=0)
    parser.add_argument("--margin", type=float, default=.9)
    args = parser.parse_args()
    if args.folded_misses < 0 or not 0 < args.margin <= 1:
        parser.error("Require a nonnegative miss count and a margin in (0, 1]")
    train(args.review, args.model, args.folded_misses, args.margin)


if __name__ == "__main__":
    main()
