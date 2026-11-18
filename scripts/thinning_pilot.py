"""Test BCCWJ-guided fragment sampling on two document-disjoint folds of the web pilot."""

import argparse
import json
import random
import re
from collections import Counter
from dataclasses import dataclass
from itertools import groupby
from statistics import mean

import fineweb_pilot as pilot
import kanji_pair_pilot as pairs
import strict_selection


FAMILIES = ("kanji", "katakana")
EXAMPLES = ("商品", "紹介", "記事", "日本")
KATAKANA_EXAMPLES = ("サイト", "サイズ", "サービス", "ページ", "メール")
MARKERS = {
    "digits": pilot.DIGIT,
    "counter": re.compile(r"[0-9０-９]+[人本匹枚冊台回個歳年月日]"),
    "quotes": re.compile(r"[「」『』]"),
    "twenty": re.compile(r"(?<![0-9０-９])[2２][0０](?![0-9０-９])|二十"),
    "adult_marker": re.compile(r"熟女|人妻"),
}
KANA = re.compile(r"[ぁ-ゖァ-ヺｦ-ﾝ]")
DRAW_SEED = 2026111803


@dataclass
class Fragment:
    counts: tuple
    positions: tuple
    markers: set


@dataclass
class Profile:
    counts: Counter
    positions: int
    documents: Counter


def eligible_texts(row, strict_cleaning, prose_passages, repeated, repeated_places):
    if prose_passages:
        from prose_passages import final_membership
        selected = final_membership(row["text"], row["url"], repeated=repeated,
                                    repeated_places=repeated_places).anchored
        for index, (text, _, _) in enumerate(pilot.flagged_candidates(row["text"])):
            if index in selected:
                yield text
        return
    for text, line, marks in pilot.flagged_candidates(row["text"]):
        if not pairs.passes_targeted_filter(text, line, marks):
            continue
        if strict_cleaning and strict_selection.selection_reasons(text, row["url"], repeated=repeated):
            continue
        yield text


def web_documents(records, offsets, *, strict_cleaning=False, prose_passages=False,
                  repeated=frozenset(), repeated_places=frozenset()):
    from kana_balance import katakana_runs

    documents = {}
    for offset, row in records:
        document = []
        for text in eligible_texts(row, strict_cleaning, prose_passages, repeated, repeated_places):
            han = Counter()
            has_kanji = False
            for is_kanji, chars in groupby(text, key=pilot.is_kanji):
                if is_kanji:
                    has_kanji = True
                    run = "".join(chars)
                    han.update(run[i:i + 2] for i in range(len(run) - 1))
            kana = Counter(katakana_runs(text))
            markers = {name for name, pattern in MARKERS.items() if pattern.search(text)}
            if pilot.LATIN.search(text) and (has_kanji or KANA.search(text)):
                markers.add("mixed_latin")
            document.append(Fragment((han, kana), (sum(han.values()), sum(kana.values())), markers))
        documents[offset] = document
    return [documents[offset] for offset in offsets]


def summarize(documents, family):
    counts, support = Counter(), Counter()
    positions = 0
    for document in documents:
        local = Counter()
        for fragment in document:
            local.update(fragment.counts[family])
            positions += fragment.positions[family]
        counts.update(local)
        support.update(local.keys())
    return Profile(counts, positions, support)


def fit(train, reference):
    # Only features seen across multiple sources can change inclusion probabilities.
    burden = {}
    for feature, count in train.counts.items():
        if train.documents[feature] >= 6 and reference.documents[feature] >= 5:
            train_rate = count / train.positions
            core_rate = reference.counts[feature] / reference.positions
            burden[feature] = max(0., 1. - core_rate / train_rate)
    return burden


def keep_probability(fragment, burdens):
    means = []
    for i, burden in enumerate(burdens):
        if fragment.positions[i]:
            excess = sum(n * burden.get(term, 0.) for term, n in fragment.counts[i].items())
            means.append(excess / fragment.positions[i])
    return 1. - 0.65 * mean(means) if means else 1.


def distance(sample, reference, vocabulary):
    # Total variation on common training-supported features and one remaining bin.
    gaps = [sample.counts[term] / sample.positions - reference.counts[term] / reference.positions
            for term in vocabulary]
    return (sum(map(abs, gaps)) + abs(sum(gaps))) / 2.


def describe(documents, references, burdens):
    profiles = [summarize(documents, i) for i in range(2)]
    all_markers = {"all", *MARKERS, "mixed_latin", "no_lexical_positions"}
    marker_fragments = Counter()
    marker_documents = Counter()
    for document in documents:
        local = Counter()
        for frag in document:
            local["all"] += 1
            local.update(frag.markers)
            if not any(frag.positions):
                local["no_lexical_positions"] += 1
        marker_fragments.update(local)
        marker_documents.update(local.keys())
    return {
        "fragments": {key: marker_fragments[key] for key in sorted(all_markers)},
        "documents": {key: marker_documents[key] for key in sorted(all_markers)},
        "positions": [profile.positions for profile in profiles],
        "distance": [distance(profiles[i], references[i], sorted(burdens[i])) for i in range(2)],
        "examples": {term: profiles[0].counts[term] for term in EXAMPLES},
        "katakana_examples": {term: profiles[1].counts[term] for term in KATAKANA_EXAMPLES},
    }


def select_fragments(documents, selected):
    chosen = []
    start = 0
    for document in documents:
        chosen.append([x for j, x in enumerate(document, start) if j in selected])
        start += len(document)
    return chosen


def experiment(documents, references, draw_seed=DRAW_SEED):
    folds = []
    for fold in (0, 1):
        training, heldout = documents[1 - fold::2], documents[fold::2]
        burdens = [fit(summarize(training, i), references[i]) for i in range(2)]
        guided_rng = random.Random(draw_seed + fold)
        probabilities = [keep_probability(frag, burdens) for doc in heldout for frag in doc]
        guided = {j for j, p in enumerate(probabilities) if guided_rng.random() < p}
        original = describe(heldout, references, burdens)
        chosen = describe(select_fragments(heldout, guided), references, burdens)
        summary = {"fold": fold, "common_features": [len(b) for b in burdens],
                   "certain_to_keep": probabilities.count(1.0), "original": original, "guided": chosen}
        # Use independent uniform draws of the same realized size for comparison.
        control_rng = random.Random(draw_seed + 10000 + fold)
        distances = []
        for run in range(20):
            control = set(control_rng.sample(range(len(probabilities)), k=len(guided)))
            uniform = describe(select_fragments(heldout, control), references, burdens)
            if run == 0:
                summary["random"] = uniform
            distances.append(uniform["distance"])
        summary["random_distances"] = distances
        folds.append(summary)
    return {"seed": draw_seed, "families": FAMILIES, "folds": folds}


def main():
    from kana_balance import profile_core
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bccwj-core", required=True, help="Path to the 2011 core_SUW.zip")
    cleaning = parser.add_mutually_exclusive_group()
    cleaning.add_argument("--strict-cleaning", action="store_true", help="Apply the earlier fragment-level rules")
    cleaning.add_argument("--prose-passages", action="store_true",
                          help="Replay the historical consecutive-passage and geographic-cues experiment before thinning")
    parser.add_argument("--draw-seed", type=int, default=DRAW_SEED, help="Seed for guided and random draws")
    args = parser.parse_args()
    han = pairs.profile_core(args.bccwj_core)
    kana = profile_core(args.bccwj_core)["kana"]
    references = (Profile(han.counts, han.positions, han.support),
                  Profile(Counter(kana["counts"]), kana["total"], Counter(kana["docs"])))
    offsets = random.Random(pilot.SEED).sample(range(pilot.POPULATION), pilot.SAMPLE_SIZE)
    repeated = repeated_places = frozenset()
    if args.prose_passages:
        from prose_pilot import selection_catalogs
        repeated, repeated_places = selection_catalogs(pilot.viewer_rows(offsets))
    elif args.strict_cleaning:
        repeated = strict_selection.locality_catalog(pilot.viewer_rows(offsets))
    documents = web_documents(pilot.viewer_rows(offsets), offsets, strict_cleaning=args.strict_cleaning,
                              prose_passages=args.prose_passages, repeated=repeated, repeated_places=repeated_places)
    report = experiment(documents, references, args.draw_seed)
    if args.strict_cleaning:
        report["strict_cleaning"] = True
    if args.prose_passages:
        report["prose_passages"] = True
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
