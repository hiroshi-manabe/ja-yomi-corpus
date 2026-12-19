"""Mine unanimous contextual corrections to a specific local reading."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import unicodedata

from yomi_reading_classifier import PAIRS
from yomi_reading_rules import SOURCE, SUFFIXES, explicit, features, predict


def observations(rows):
    for doc, sid, local, reviewed in rows:
        gold = {}
        start = 0
        for word, kana, target in reviewed:
            if target and kana:
                gold[start, word] = kana
            start += len(word)
        start = 0
        for i, (word, old) in enumerate(local):
            if new := gold.get((start, word)):
                prev = local[i-1][0] if i else ""
                nxt = local[i+1][0] if i+1 < len(local) else ""
                yield doc, sid, word, old, new, prev, nxt
            start += len(word)


def learn(samples):
    # One repeated example is one document. Conflicting readings always veto
    # the rule, even if the disagreement happens within a single document.
    support = defaultdict(set)
    for doc, _, word, old, new, *_ in samples:
        if old and old != new and word not in PAIRS and word not in {"品", "色", "分", "間", "巻", "袋", "足"}:
            support[word, old, new].add(doc)
    eligible = {(w, old) for (w, old, _), docs in support.items() if len(docs) >= 3}
    counts = defaultdict(lambda: defaultdict(set))
    for doc, _, word, old, new, prev, nxt in samples:
        if (word, old) in eligible and (word, old) not in SUFFIXES and word not in {"付", "付け", "勝手", "日本"}:
            for key in features(prev, nxt):
                counts[word, old, key][new].add(doc)
    table = {}
    for (word, old, key), votes in counts.items():
        if len(votes) != 1 or old in votes:
            continue
        reading, docs = next(iter(votes.items()))
        # A right neighbor alone cannot license a voicing change determined
        # by the omitted left compound member.
        if (key.startswith(("right:", "start:"))
                and (old[1:] == reading[1:] or unicodedata.normalize("NFD", reading[0]).endswith(("\u3099", "\u309a")))):
            continue
        if len(docs) >= (3 if key.startswith(("left:", "right:")) else 4):
            table.setdefault(word, {}).setdefault(old, {})[key] = reading
    return table


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("export", type=Path)
    parser.add_argument("--through", type=int, required=True)
    parser.add_argument("--output", type=Path, default=SOURCE)
    args = parser.parse_args()
    with args.export.open(encoding="utf-8") as lines:
        samples = list(observations(map(json.loads, lines)))
    table = learn([r for r in samples if r[0] <= args.through])
    args.output.write_text(json.dumps(table, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    results = Counter()
    for doc, sid, word, old, new, prev, nxt in samples:
        if not old and word.lower() != "wordpress":
            continue
        guess = predict(table, word, old, prev, nxt)
        if guess and guess != old:
            source = "fixed" if explicit(word, old, prev, nxt) else "learned"
            results[(doc-1)//500, source, "gain" if new == guess else "loss" if new == old else "other"] += 1
            if new != guess:
                print(doc, sid, source, prev, word, nxt, old, guess, new)
    print(results)


if __name__ == "__main__":
    main()
