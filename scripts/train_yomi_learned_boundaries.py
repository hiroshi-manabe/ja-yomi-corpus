"""Mine local joins and common katakana components from a frozen baseline export.

Use benchmark_yomi_local.py --export with learning disabled. One vote per
document per layout, with disagreement inside a document vetoing its vote.
"""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import re

from yomi_learned_boundaries import KATAKANA, MODEL, katakana_cut
from yomi_sudachi_core import excluded_headwords

# Numeric, alphabetic, punctuation and katakana layouts have separate policies.
JOIN = re.compile(r"[ぁ-ゖ一-龥々]+")
NUMERIC = re.compile(r"[一二三四五六七八九十百千万億兆零]")


def contexts(units, i, count):
    left = units[i - 1] if i else "^"
    right = units[i + count] if i + count < len(units) else "$"
    return (("", ""), (left, ""), ("", right))


def observations(local, gold):
    ends = {0}
    p = 0
    for word in gold:
        p += len(word)
        ends.add(p)
    start = 0
    for i, (a, b) in enumerate(zip(local, local[1:])):
        middle = start + len(a)
        merged = start in ends and middle not in ends and middle + len(b) in ends
        if not merged or (JOIN.fullmatch(a + b) and not NUMERIC.search(a + b)):
            for left, right in contexts(local, i, 2):
                yield (a, b, left, right), merged
        start = middle


def learn(rows):
    edits = defaultdict(dict)
    corpus = []
    katakana = defaultdict(set)
    for doc, _, baseline, reviewed in rows:
        local = [word for word, _ in baseline]
        gold = [word for word, *_ in reviewed]
        if "".join(local) != "".join(gold):
            raise ValueError("Review text differs from source")
        corpus.append((doc, local, gold))
        for word in gold:
            if KATAKANA.fullmatch(word):
                katakana[word].add(doc)
        for key, merged in observations(local, gold):
            if merged:
                edits[key][doc] = True

    # Contrast the actual local corrections with *all* competing unigram,
    # bigram and trigram layouts, including phrases Sudachi got right.
    edits = {k: v for k, v in edits.items() if len(v) >= 3 and k[0] + k[1] not in excluded_headwords()}
    merged_words = defaultdict(list)
    for a, b in {(a, b) for a, b, *_ in edits}:
        merged_words[a + b].append((a, b))
    evidence = defaultdict(dict)
    for doc, local, gold in corpus:
        for key, merged in observations(local, gold):
            if not merged and key in edits:
                edits[key][doc] = False
        for i, word in enumerate(gold):
            for pair in merged_words.get(word, ()):
                for context in contexts(gold, i, 1):
                    key = pair + context
                    if key in edits:
                        evidence[key].setdefault(doc, True)
            if i + 1 < len(gold):
                for context in contexts(gold, i, 2):
                    key = (word, gold[i + 1], *context)
                    if key in edits:
                        evidence[key][doc] = False

    joins = []
    for key, votes in sorted(edits.items()):
        corrected = Counter(votes.values())
        observed = Counter(evidence[key].values())
        if (corrected[True] >= max(3, 2 * corrected[False])
                and observed[True] >= max(3, (3 if any(key[2:]) else 6) * observed[False])):
            if not any(key[2:]) or (*key[:2], "", "") not in joins:
                joins.append(key)

    parts = {word for word, docs in katakana.items() if len(docs) >= 4}
    keep = [word for word in katakana if katakana_cut(word, parts)]
    return dict(joins=joins, parts=sorted(parts), keep=sorted(keep))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("export", type=Path)
    parser.add_argument("--through", type=int, required=True)
    parser.add_argument("--output", type=Path, default=MODEL)
    args = parser.parse_args()
    with args.export.open(encoding="utf-8") as lines:
        model = learn(row for row in map(json.loads, lines) if row[0] <= args.through)
    args.output.write_text(json.dumps(model, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(model["joins"], len(model["parts"]), len(model["keep"]))


if __name__ == "__main__":
    main()
