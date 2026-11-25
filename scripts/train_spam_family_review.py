"""Train review models separately within applicable, labeled spam families."""

import argparse
from collections import Counter, defaultdict
import hashlib
from io import BytesIO
import json
from pathlib import Path

from draw_spam_precision_audit import site_host
from draw_spam_sentence_audit import load, source_pages
from selection_manifest import _publish
from spam_family_review import FAMILY_TERMS, FAMILY_VERSION, families
from spam_recall_model import context, matrix, score


def reviewed_examples(inputs):
    seen = set()
    for draw_file, label_file in inputs:
        draw, labels = load(Path(draw_file)), load(Path(label_file))
        cases = draw["cases"]
        if set(labels) != {str(case["index"]) for case in cases}:
            raise ValueError(f"Family labels must cover the whole draw: {draw_file}")
        records = {row["row"]: row["record"]
                   for row in source_pages(sorted(Path(draw["frame"]).glob("scan-*.json.gz")))
                   if "record" in row}
        for case in cases:
            label = labels[str(case["index"])]
            if label == "uncertain":
                continue
            row, start, end = case["row"], case["start"], case["end"]
            record = records[row]
            if row in seen or record["text"][start:end] != case["text"]:
                raise ValueError(f"Duplicate positive or mismatched source offsets: {row}")
            seen.add(row)
            yield label, families(record), context(record, start, end), site_host(case["url"])


def train(output, inputs, only=None, base=None):
    from joblib import dump, load as load_models
    import numpy as np
    from sklearn.linear_model import LogisticRegression
    from sklearn.model_selection import StratifiedGroupKFold
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    examples = list(reviewed_examples(inputs))
    coverage = Counter((label, label in applicable) for label, applicable, _, _ in examples
                       if label != "nonspam")
    cases = defaultdict(list)
    prepared = []
    for label, applicable, features, host in examples:
        usable = applicable if label == "nonspam" else applicable & {label}
        if only:
            usable = usable & {only}
        if usable:
            for kind in usable:
                cases[kind].append((len(prepared), int(label != "nonspam"), host))
            prepared.append(features)
    sparse, dense = matrix(prepared)
    models, validation = {}, {}
    if base:
        version, models = load_models(base)
        if version != FAMILY_VERSION:
            raise ValueError("Base model uses a different family feature schema")
    for kind, picked in sorted(cases.items()):
        indices, labels, hosts = zip(*picked, strict=True)
        labels = np.array(labels)
        negative_minimum = 12 if kind == "locality" else 30
        if sum(labels) < 8 or sum(labels == 0) < negative_minimum:
            continue
        lexical, shape = sparse[list(indices)], dense[list(indices)]
        left = LogisticRegression(C=8, class_weight="balanced", solver="liblinear", max_iter=125)
        right = make_pipeline(StandardScaler(), LogisticRegression(
            C=.2, class_weight="balanced", solver="liblinear", max_iter=125))
        heldout = np.zeros(len(labels))
        for tr, te in StratifiedGroupKFold(3, shuffle=True, random_state=18).split(shape, labels, hosts):
            left.fit(lexical[tr], labels[tr])
            right.fit(shape[tr], labels[tr])
            heldout[te] = score(left, right, lexical[te], shape[te])
        threshold = float(min(heldout[labels == 1]) * .95)
        validation[kind] = {
            "confirmed_spam": int(sum(labels)),
            "nonspam_controls": int(sum(labels == 0)),
            "nonspam_controls_flagged": int(sum((labels == 0) & (heldout >= threshold))),
            "threshold": threshold,
        }
        left.fit(lexical, labels)
        right.fit(shape, labels)
        models[kind] = (threshold, left, right)
    if not validation:
        raise ValueError("No family has enough independently reviewed cases")
    buf = BytesIO()
    dump((FAMILY_VERSION, models), buf, compress=3)
    blob = buf.getvalue()
    _publish(output, blob)
    summary = {"model_sha256": hashlib.sha256(blob).hexdigest(), "families": sorted(models),
               "gating": {kind: {"eligible": coverage[kind, True], "outside_gate": coverage[kind, False]}
                          for kind in (*FAMILY_TERMS, "unclassified")},
               "validation": validation}
    _publish(output.with_suffix(".json"), (json.dumps(summary, indent=2) + "\n").encode())
    print(json.dumps(summary, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", type=Path)
    parser.add_argument("--review", nargs=2, metavar=("DRAW", "LABELS"), action="append", required=True)
    parser.add_argument("--only", choices=sorted(FAMILY_TERMS))
    parser.add_argument("--base-model", type=Path, help="Preserve other previously trained family scorers")
    args = parser.parse_args()
    train(args.model, args.review, args.only, args.base_model)


if __name__ == "__main__":
    main()
