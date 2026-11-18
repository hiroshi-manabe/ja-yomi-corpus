"""Compare document and passage selection on the pinned FineWeb2 Japanese pilot."""

import argparse
import json
import random
import re
from collections import Counter
from dataclasses import dataclass, field
from itertools import groupby
from urllib.parse import urlsplit

import fineweb_pilot as pilot
import kana_balance
import kanji_pair_pilot as pairs
import locality_templates
import prose_passages
import strict_selection
import thinning_pilot


STAGES = ("narrow", "strict", "document_gate", "local_runs", "anchored", "locality_fragments", "final")
FAMILIES = ("kanji", "kanji_pairs", "katakana_runs")
SUPPORT_LIMIT = 5
RANDOM_SEED = 2026111907
RANDOM_DRAWS = 20
END = re.compile(r"([!?！？]+)[" + re.escape(strict_selection.CLOSERS) + r"]*\Z")


def selection_catalogs(records):
    """Collect both locality-template inventories in one pass over eligible source text."""
    observations = (
        (fragment, row["url"])
        for _, row in records
        for fragment, line, marks in pilot.flagged_candidates(row["text"])
        if pairs.passes_targeted_filter(fragment, line, marks)
    )
    return locality_templates.place_catalogs(observations)


def document_masks(row, repeated, repeated_places):
    """Return masks indexed in the original candidate order, before filtering."""
    raw = list(pilot.flagged_candidates(row["text"]))
    narrow = {i for i, (s, line, marks) in enumerate(raw) if pairs.passes_targeted_filter(s, line, marks)}
    basic = prose_passages.passage_membership(row["text"], row["url"], repeated=repeated)
    final = prose_passages.final_membership(row["text"], row["url"], repeated=repeated,
                                           repeated_places=repeated_places)
    before_page = final.anchored
    if locality_templates.geographic_page_reasons(row["text"]):
        before_page = prose_passages.final_membership(row["text"], row["url"], repeated=repeated,
                                                     repeated_places=repeated_places, apply_page_filter=False).anchored
    return [s for s, _, _ in raw], {
        "narrow": narrow, "strict": basic.strict, "document_gate": basic.document_gate,
        "local_runs": basic.local_runs, "anchored": basic.anchored,
        "locality_fragments": before_page, "final": final.anchored,
        "context_directory_hits": {i for i, reasons in final.reasons.items() if "place_directory_context" in reasons},
    }


def lexical_types(text):
    kanji = set()
    bigrams = set()
    for is_kanji, characters in groupby(text, key=pilot.is_kanji):
        if is_kanji:
            run = "".join(characters)
            kanji.update(run)
            bigrams.update(run[i:i + 2] for i in range(len(run) - 1))
    return kanji, bigrams, set(kana_balance.katakana_runs(text))


def marker_names(text, url, repeated_places):
    names = {name for name, pattern in thinning_pilot.MARKERS.items() if pattern.search(text)}
    if pilot.LATIN.search(text) and (thinning_pilot.KANA.search(text) or any(map(pilot.is_kanji, text))):
        names.add("mixed_latin")
    if locality_templates.has_place_mention(text):
        names.add("place_mention")
    if locality_templates.place_template_reasons(text, url, repeated=repeated_places):
        names.add("place_template_candidate")
    ending = END.search(text)
    if ending:
        if "?" in ending[1] or "？" in ending[1]:
            names.add("question_end")
        if "!" in ending[1] or "！" in ending[1]:
            names.add("exclamation_end")
    return names


@dataclass
class StageCounts:
    fragments: Counter = field(default_factory=Counter)
    documents: Counter = field(default_factory=Counter)
    hosts: set = field(default_factory=set)

    def add(self, host, selected, markers):
        if selected:
            self.hosts.add(host)
            totals = Counter(name for i in selected for name in markers[i])
            totals["all"] = len(selected)
            self.fragments.update(totals)
            self.documents.update(totals.keys())

    def summary(self):
        return {"fragments": self.fragments, "documents": self.documents, "hosts": len(self.hosts)}


def document_support(documents):
    """Count each spelling once per document, regardless of repetition."""
    counts = [Counter() for _ in FAMILIES]
    for fragments in documents:
        for family, counter in enumerate(counts):
            local = set()
            for types in fragments:
                local.update(types[family])
            counter.update(local)
    return counts


def spelling_losses(before, after, controls):
    stable = [term for term, count in before.items() if count >= SUPPORT_LIMIT]
    missing = [term for term in stable if not after[term]]
    low = [term for term in stable if after[term] and 3 * after[term] <= before[term]]

    def examples(terms):
        ordered = sorted(terms, key=lambda term: (after[term] / before[term], -before[term], term))
        return [{"term": t, "before_docs": before[t], "after_docs": after[t],
                 "uniform_mean_docs": round(sum(c[t] for c in controls) / len(controls), 1)}
                for t in ordered[:10]]

    null_missing = [sum(c[t] == 0 for t in stable) for c in controls]
    return {"baseline_types": len(before), "retained_types": len(after),
            "baseline_types_in_at_least_five_docs": len(stable), "missing_supported_types": len(missing),
            "uniform_missing_supported_types_range": [min(null_missing), max(null_missing)],
            "missing_including_rare": len(before.keys() - after.keys()), "missing_examples": examples(missing),
            "nonzero_types_at_most_one_third_of_source_support": len(low), "low_support_examples": examples(low)}


def compare_spellings(strict_documents, final_documents):
    before = document_support(strict_documents)
    after = document_support(final_documents)
    coords = [(d, f) for d, doc in enumerate(strict_documents) for f in range(len(doc))]
    final_size = sum(map(len, final_documents))
    controls = []
    rng = random.Random(RANDOM_SEED)
    for _ in range(RANDOM_DRAWS):
        sampled = [[] for _ in strict_documents]
        for d, f in rng.sample(coords, final_size):
            sampled[d].append(strict_documents[d][f])
        controls.append(document_support(sampled))
    return {name: spelling_losses(before[i], after[i], [c[i] for c in controls])
            for i, name in enumerate(FAMILIES)}


def profile(records, repeated=frozenset(), repeated_places=frozenset()):
    stages = {name: StageCounts() for name in STAGES}
    strict_documents = []
    final_documents = []
    page_removals = {}
    for _, row in records:
        texts, masks = document_masks(row, repeated, repeated_places)
        host = urlsplit(row["url"]).hostname
        markers = [marker_names(s, row["url"], repeated_places) for s in texts]
        for i in masks["context_directory_hits"]:
            markers[i].add("place_directory_context")
        for stage, counts in stages.items():
            counts.add(host, masks[stage], markers)
        for reason in locality_templates.geographic_page_reasons(row["text"]):
            counts = page_removals.setdefault(reason, StageCounts())
            counts.add(host, masks["locality_fragments"] - masks["final"], markers)
        types = {i: lexical_types(texts[i]) for i in sorted(masks["strict"])}
        strict_documents.append(list(types.values()))
        final_documents.append([types[i] for i in sorted(masks["final"])])
    return {"revision": pilot.REVISION, "sample_seed": pilot.SEED,
            "uniform_draw_seed": RANDOM_SEED, "uniform_draws": RANDOM_DRAWS,
            "commercial_prefix_families": len(repeated), "place_anywhere_families": len(repeated_places),
            "stages": {stage: c.summary() for stage, c in stages.items()},
            "page_rule_removals": {r: c.summary() for r, c in sorted(page_removals.items())},
            "spelling_support": compare_spellings(strict_documents, final_documents)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    offsets = random.Random(pilot.SEED).sample(range(pilot.POPULATION), pilot.SAMPLE_SIZE)
    catalogs = selection_catalogs(pilot.viewer_rows(offsets))
    report = profile(pilot.viewer_rows(offsets), *catalogs)
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
