"""Compare adjacent kanji in the FineWeb2 Japanese pilot and half-weight BCCWJ core."""

import argparse
import io
import json
import random
import re
import unicodedata
import zipfile
from collections import Counter
from itertools import groupby

import fineweb_pilot as pilot


BRACKETS_ONLY = re.compile(r"[\s\[\]【】()（）「」『』]+")
NUMERIC_LINE = re.compile(r"[0-9０-９]+(?:[:：.．][0-9０-９]+)?")


class PairProfile:
    def __init__(self):
        self.counts = Counter()
        self.exact = Counter()
        self.support = Counter()
        self.max_document = Counter()
        self.documents = 0
        self.fragments = 0
        self.kanji = 0
        self.positions = 0

    def add_document(self, fragments, weight=1):
        counts = Counter()
        fragment_count = 0
        for fragment in fragments:
            fragment_count += 1
            for is_kanji, chars in groupby(fragment, key=pilot.is_kanji):
                if is_kanji:
                    run = "".join(chars)
                    self.kanji += weight * len(run)
                    counts.update(run[i:i + 2] for i in range(len(run) - 1))
                    if len(run) == 2:
                        self.exact[run] += weight
        self.documents += int(fragment_count > 0)
        self.fragments += weight * fragment_count
        self.support.update(counts.keys())
        for pair, count in counts.items():
            weighted = weight * count
            self.counts[pair] += weighted
            self.max_document[pair] = max(self.max_document[pair], weighted)
            self.positions += weighted

    def summary(self):
        return {"documents": self.documents, "fragments": self.fragments, "kanji": self.kanji,
                "pair_positions": self.positions, "pair_types": len(self.counts),
                "exact_two_runs": sum(self.exact.values())}

    def pair_stats(self, pair):
        rate = round(10000 * self.counts[pair] / self.positions, 2) if self.positions else None
        return {"occurrences": self.counts[pair], "documents": self.support[pair],
                "per_10000_pairs": rate,
                "exact_two_runs": self.exact[pair], "max_document_occurrences": self.max_document[pair]}


def passes_targeted_filter(fragment, line, marks):
    return (not marks and not BRACKETS_ONLY.fullmatch(fragment)
            and not NUMERIC_LINE.fullmatch(line) and line not in {"無料", "更新日"})


def profile_web(records):
    raw, targeted = PairProfile(), PairProfile()
    for _, row in records:
        original, retained = [], []
        for fragment, line, marks in pilot.flagged_candidates(row["text"]):
            original.append(fragment)
            if passes_targeted_filter(fragment, line, marks):
                retained.append(fragment)
        raw.add_document(original)
        targeted.add_document(retained)
    return raw, targeted


def reconstruct_sample(rows, *, start_column=2, text_column=23):
    """Rebuild one original or normalized text span per unique offset pair."""
    spans = {}
    for row in rows:
        if len(row) != 25:
            raise ValueError("Expected the 25-column core_SUW.txt used for the balance study")
        span = int(row[start_column]), int(row[start_column + 1])
        if spans.setdefault(span, row[text_column]) != row[text_column]:
            raise ValueError("Conflicting surfaces at the same source offsets")
    pieces = []
    end = None
    for (left, right), text in sorted(spans.items()):
        if end is not None:
            if left < end:
                raise ValueError("Overlapping original spans")
            if left > end:
                pieces.append(" ")  # Missing source characters break adjacency.
        pieces.append(text)
        end = right
    return "".join(pieces)


def profile_core(path):
    core = PairProfile()
    seen = set()
    with zipfile.ZipFile(path) as archive, archive.open("core_SUW.txt") as member:
        rows = (line.rstrip("\r\n").split("\t") for line in io.TextIOWrapper(member, encoding="utf-8"))
        for sample, group in groupby(rows, key=lambda row: (row[0], row[1])):
            if sample in seen:
                raise ValueError("Source sample rows are not contiguous")
            seen.add(sample)
            weight = 0.5 if sample[0] in {"OW", "PN"} else 1
            core.add_document(pilot.candidates(reconstruct_sample(group)), weight)
    return core


def largest_gaps(web, core):
    # Sorting by the cross product gives the same ranking as signed rates,
    # with the same denominator for every pair and no rounding before ranking.
    differences = {pair: web.counts[pair] * core.positions - core.counts[pair] * web.positions
                   for pair in web.counts.keys() | core.counts.keys()}
    result = {}
    for label, side, direction in (("web_higher", web, 1), ("core_higher", core, -1)):
        eligible = (p for p, gap in differences.items()
                    if direction * gap > 0 and side.support[p] >= 10
                    and 4 * side.max_document[p] <= side.counts[p])
        ranked = sorted(eligible, key=lambda p: (-direction * differences[p], p))[:10]
        result[label] = [{"pair": p, "web": web.pair_stats(p), "core": core.pair_stats(p)} for p in ranked]
    return result


def largest_filter_losses(raw, targeted):
    lost = raw.counts - targeted.counts
    ranked = sorted(lost, key=lambda pair: (-lost[pair], pair))[:10]
    return [{"pair": pair, "removed_occurrences": lost[pair], "raw": raw.pair_stats(pair),
             "targeted": targeted.pair_stats(pair)} for pair in ranked]


def top_fifty(counts):
    return set(sorted(counts, key=lambda pair: (-counts[pair], pair))[:50])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bccwj-core", required=True, help="Path to the original 2011 core_SUW.zip")
    args = parser.parse_args()
    core = profile_core(args.bccwj_core)
    offsets = random.Random(pilot.SEED).sample(range(pilot.POPULATION), pilot.SAMPLE_SIZE)
    raw, targeted = profile_web(pilot.viewer_rows(offsets))
    profiles = {"core": core, "raw": raw, "targeted": targeted}
    report = {"revision": pilot.REVISION, "seed": pilot.SEED, "unicode": unicodedata.unidata_version,
              "profiles": {name: profile.summary() for name, profile in profiles.items()},
              "top_50_overlap": {
                  "raw_and_targeted": len(top_fifty(raw.counts) & top_fifty(targeted.counts)),
                  "targeted_and_core": len(top_fifty(targeted.counts) & top_fifty(core.counts)),
                  "exact_two_targeted_and_core": len(top_fifty(targeted.exact) & top_fifty(core.exact)),
              },
              "filter_losses": largest_filter_losses(raw, targeted),
              "raw_vs_core": largest_gaps(raw, core), "targeted_vs_core": largest_gaps(targeted, core)}
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
