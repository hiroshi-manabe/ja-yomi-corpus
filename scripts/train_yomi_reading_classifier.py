"""Fit independent L2 logistic models to benchmark_yomi_local.py --export rows."""
import argparse
from collections import Counter, defaultdict
import json
from math import exp
from pathlib import Path

from yomi_reading_classifier import PAIRS, features, prediction


def spans(parts):
    a = 0
    for word, *_ in parts:
        yield a, a + len(word), word
        a += len(word)


def samples(path, through):
    result = defaultdict(list)
    with path.open(encoding="utf-8") as data:
        for row in data:
            number, sid, initial, reviewed = json.loads(row)
            if number > through or not any(w in PAIRS for w, _ in initial):
                continue
            text = "".join(w for w, _ in initial)
            units = list(spans(initial))
            labels = {span: kana for span, (_, kana, target) in zip(spans(reviewed), reviewed) if target}
            for i, (span, (word, old)) in enumerate(zip(units, initial)):
                if word not in PAIRS or old not in PAIRS[word] or not (gold := labels.get(span)):
                    continue
                active = tuple(features(text, units, i, old))
                result[word].append((number, sid, active, old, gold))
    return result


def fit(word, examples):
    # One vote per distinct context and label per document. Exclude rare lexical
    # features so isolated spellings cannot become strong predictors.
    support = defaultdict(set)
    observations = {}
    for number, _, active, _, gold in examples:
        if gold in PAIRS[word]:
            observations[number, active, gold] = PAIRS[word].index(gold)
            for f in active:
                support[f].add(number)
    columns = {f: [] for f, docs in support.items() if len(docs) >= 3}
    for i, (_, active, _) in enumerate(observations):
        for f in active:
            if f in columns:
                columns[f].append(i)
    labels = list(observations.values())
    logits = [0.] * len(labels)
    weights = dict.fromkeys(columns, 0.)
    # Cyclic coordinate Newton updates with a unit L2 penalty.
    for _ in range(60):
        change = 0.
        for f, indexes in columns.items():
            gradient, curvature = -weights[f], 1.
            for i in indexes:
                p = 1 / (1 + exp(-logits[i]))
                gradient += labels[i] - p
                curvature += p * (1 - p)
            delta = max(-1., min(1., gradient / curvature))
            change = max(change, abs(delta))
            weights[f] += delta
            for i in indexes:
                logits[i] += delta
        if change < 1e-4:
            break
    return {f: round(v * 1000) for f, v in weights.items() if abs(v) >= 0.01}


def evaluate(rows, weights, verbose=False):
    changes = Counter()
    for word, examples in rows.items():
        for number, sid, active, old, gold in examples:
            new = prediction(word, active, weights[word])
            if new and new != old:
                changes[word, "corrected" if gold == new else "regressed" if gold == old else "other"] += 1
                if verbose:
                    print(number, sid, word, old, new, gold)
    return changes


def train(rows):
    return {word: fit(word, rows.get(word, ())) for word in PAIRS}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--train-through", type=int, required=True)
    parser.add_argument("--evaluate-through", type=int)
    parser.add_argument("--cross-validate", action="store_true", help="Five document folds over training data")
    args = parser.parse_args()
    if args.evaluate_through is not None and args.evaluate_through <= args.train_through:
        parser.error("--evaluate-through must be greater than --train-through")
    rows = samples(args.input, args.evaluate_through or args.train_through)
    training = {word: [r for r in examples if r[0] <= args.train_through] for word, examples in rows.items()}
    if args.cross_validate:
        total = Counter()
        for fold in range(5):
            partial = train({w: [r for r in rs if r[0] % 5 != fold] for w, rs in training.items()})
            total.update(evaluate({w: [r for r in rs if r[0] % 5 == fold] for w, rs in training.items()}, partial))
        print("Cross-validation", total)
    weights = train(training)
    args.output.write_text(json.dumps(weights, ensure_ascii=False, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    if args.evaluate_through:
        held_out = {word: [r for r in examples if r[0] > args.train_through] for word, examples in rows.items()}
        print("Held-out", evaluate(held_out, weights, verbose=True))


if __name__ == "__main__":
    main()
