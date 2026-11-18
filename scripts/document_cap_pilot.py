"""Compare per-document caps and equal-volume uniform draws on one reserved selection frame."""

import argparse
import hashlib
import json
import math
import random
import statistics
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path

from compare_selection import evaluate_row, spellings
from fineweb_pilot import REVISION
from privacy_screen import private_spans, public_fragment_mask
from review_selection_sample import audit_frame
from source_snapshot import selected_rows
from thinning_pilot import MARKERS

FRAME_SEED = 2026111921
DRAW_SEED = 2026111927
PANEL_SEED = 2026111928
REPEATS = 100
FAMILIES = ("kanji", "kanji_pairs", "katakana")


@dataclass
class Observation:
    row: int
    parts: list
    public: set
    ids: list
    spelling: list
    markers: list


def collect():
    records = []
    frame = audit_frame(FRAME_SEED)
    for row, data in selected_rows(frame, columns=("text",)):
        parts, masks = evaluate_row(data)
        keep = sorted(masks["hybrid"])
        if keep:
            public = public_fragment_mask(parts, private_spans(data["text"]))
            assert set(keep) <= public
            records.append(Observation(row, parts, public, keep, [spellings(parts[i].text) for i in keep],
                                       [{k for k, rx in MARKERS.items() if rx.search(parts[i].text)} for i in keep]))
    return records


def ordered(records):
    return sorted(records, key=lambda r: (-len(r.ids), r.row))


def review_panel(records):
    ordered_docs = ordered(records)
    strata = [ordered_docs[:10], ordered_docs[10:40], ordered_docs[40:]]
    rng = random.Random(PANEL_SEED)
    drawn = []
    for h, (population, take) in enumerate(zip(strata, [10, 8, 20])):
        for rec in rng.sample(population, min(take, len(population))):
            centers = rng.sample(rec.ids, min(3, len(rec.ids)))
            drawn.append((h, len(population), rec, centers))
    rng.shuffle(drawn)
    return drawn


def show_panel(records, first=0, last=None):
    for pos, (_, _, doc, centers) in enumerate(review_panel(records)[first:last], 1 + first):
        examples = []
        for i in centers:
            item = doc.parts[i].text
            middle = item if len(item) <= 100 else item[:60] + "…" + item[-36:]
            before = doc.parts[i-1].text[-35:] if i-1 in doc.public else ""
            after = doc.parts[i+1].text[:35] if i+1 in doc.public else ""
            examples.append([before, middle, after])
        print(pos, doc.row, json.dumps(examples, ensure_ascii=False))


def interval(values):
    vals = sorted(values)
    return [round(statistics.mean(vals), 2), round(vals[math.floor(.025*(len(vals)-1))], 2),
            round(vals[math.ceil(.975*(len(vals)-1))], 2)]


def metrics(records, draw, supported, top):
    found = [set() for _ in FAMILIES]
    count_docs = set()
    markers = Counter()
    for d, i in draw:
        count_docs.add(d)
        row = records[d]
        for f, types in zip(found, row.spelling[i]):
            f.update(types)
        markers.update(row.markers[i])
    return {"documents": len(count_docs), "top_ten_sentences": sum(records[d].row in top for d, _ in draw),
            **{name + "_types": len(x) for name, x in zip(FAMILIES, found)},
            **{name + "_supported": len(x & y) for name, x, y in zip(FAMILIES, found, supported)},
            **{k: markers[k] for k in MARKERS}}


def _log_miss(population, hits, draw):
    if population - hits < draw:
        return -math.inf
    a, b = min(draw, hits), max(draw, hits)
    return sum(math.log1p(-b / (population - i)) for i in range(a))


def presence_changes(records, cap, size, supported):
    """Exact fixed-frame probability of at least one occurrence of each written form."""
    n = sum(len(d.ids) for d in records)
    result = {}
    for k, family in enumerate(FAMILIES):
        counts = defaultdict(list)
        for d in records:
            occurrences = Counter(x for sets in d.spelling for x in sets[k] if x in supported[k])
            for form, hits in occurrences.items():
                counts[form].append((len(d.ids), hits))
        diffs = []
        for form, observed in counts.items():
            capped = -math.expm1(sum(_log_miss(m, hits, min(cap, m)) for m,hits in observed))
            uniform = -math.expm1(_log_miss(n, sum(hits for _,hits in observed), size))
            diffs.append((capped - uniform, form, len(observed), capped, uniform))
        result[family] = {"down_at_least_20_points": sum(d <= -.2 for d, *_ in diffs),
                          "up_at_least_20_points": sum(d >= .2 for d, *_ in diffs),
                          "largest_drops": [[f, ns, round(pc, 3), round(pu, 3)]
                                            for _,f,ns,pc,pu in sorted(diffs)[:5]]}
    return result


def matched_draws(records, universe, cap, repeat):
    capped = random.Random(f"{DRAW_SEED}:{cap}:{repeat}:cap")
    uniform = random.Random(f"{DRAW_SEED}:{cap}:{repeat}:uniform")
    draw = [(d, i) for d, row in enumerate(records)
            for i in capped.sample(range(len(row.ids)), min(cap, len(row.ids)))]
    return draw, uniform.sample(universe, len(draw))


def summary(records):
    universe = [(d, i) for d, row in enumerate(records) for i in range(len(row.ids))]
    baseline = [Counter() for _ in FAMILIES]
    for doc in records:
        for k in range(3):
            baseline[k].update(set().union(*(x[k] for x in doc.spelling)))
    supported = [{s for s, n in family.items() if n >= 5} for family in baseline]
    top = {r.row for r in ordered(records)[:10]}
    result = {"revision": REVISION, "frame_seed": FRAME_SEED, "draw_seed": DRAW_SEED, "panel_seed": PANEL_SEED,
              "draw_repeats": REPEATS, "source_documents": len(audit_frame(FRAME_SEED)),
              "eligible_documents": len(records), "eligible_sentences": len(universe),
              "spelling_support_minimum_documents": 5, "supported_types": dict(zip(FAMILIES, map(len,supported))),
              "population": metrics(records, universe, supported, top), "caps": {}}
    for cap in (1, 3, 8):
        pairs = []
        n = sum(min(cap, len(r.ids)) for r in records)
        for repeat in range(REPEATS):
            capped, uniform = matched_draws(records, universe, cap, repeat)
            pairs.append((metrics(records, capped, supported, top), metrics(records, uniform, supported, top)))
        trial = {"sentences": n}
        keys = pairs[0][0].keys()
        for position, name in enumerate(("capped", "uniform")):
            trial[name] = {key: interval([p[position][key] for p in pairs]) for key in keys}
        trial["paired_difference"] = {key: interval([a[key] - b[key] for a, b in pairs]) for key in keys}
        trial["supported_form_presence"] = presence_changes(records, cap, n, supported)
        result["caps"][cap] = trial
    result["eligible_spans_sha256"] = eligibility_digest(records)
    illustrate = random.Random(f"{PANEL_SEED}:demonstrate")
    result["illustrations_cap3_first_draw"] = {}
    for name, draw in zip(("capped", "uniform"), matched_draws(records, universe, 3, 0)):
        spans = []
        for d, i in illustrate.sample(draw, 4):
            doc = records[d]
            part = doc.parts[doc.ids[i]]
            spans.append([doc.row, part.start, part.end])
        result["illustrations_cap3_first_draw"][name] = spans
    return result


def eligibility_digest(records):
    checksum = hashlib.sha256()
    for doc in records:
        for i in doc.ids:
            part = doc.parts[i]
            checksum.update(f"{doc.row}:{part.start}:{part.end}:".encode())
            checksum.update(hashlib.blake2b(part.text.encode(), digest_size=16).digest())
    return checksum.hexdigest()


def summarize_review(records, labels):
    # Stratified random document review (top ten are a census); random sentences within each.
    strata = {}
    all_sizes = Counter()
    checked = Counter()
    for pos, (h, population, doc, centers) in enumerate(review_panel(records), 1):
        saved = labels[str(doc.row)]
        current = [[doc.parts[i].start, doc.parts[i].end, hashlib.blake2b(
            doc.parts[i].text.encode(), digest_size=16).hexdigest()] for i in centers]
        if current != saved["spans"]:
            raise ValueError(f"Reviewed spans or source text changed at example {pos}")
        label = saved["labels"]
        if len(label) != len(centers) or not set(label) <= set("psfa?"):
            raise ValueError(f"Invalid quality labels for panel example {pos}")
        checked.update(label)
        all_sizes[h] = population
        strata.setdefault(h, []).append((len(doc.ids), label))

    def estimated(sample, cap, positive):
        amount = 0
        for h, rows in sample.items():
            weighted = []
            for size, labels in rows:
                m = sum(s in positive for s in labels) / len(labels)
                weighted.append((size if cap is None else min(cap, size)) * m)
            amount += all_sizes[h] * statistics.mean(weighted)
        population = sum(len(d.ids) if cap is None else min(cap, len(d.ids)) for d in records)
        return 100 * amount / population

    known_spam = {d.row for _, _, d, _ in review_panel(records) if "s" in labels[str(d.row)]["labels"]}
    exposures = {}
    for cap in [None, 1, 3, 8]:
        sizes = {doc.row: min(cap, len(doc.ids)) if cap else len(doc.ids) for doc in records}
        exposures[str(cap or "uniform")] = {"sentences": sum(sizes[row] for row in known_spam),
                                           "out_of": sum(sizes.values())}
    inspected = []
    for h, rank in enumerate(["1-10", "11-40", "41+"]):
        labels_for_stratum = "".join(pair[1] for pair in strata[h])
        inspected.append({"eligible_document_rank": rank, "population": all_sizes[h],
                          "inspected_documents": len(strata[h]), "sentences": len(labels_for_stratum),
                          "observed": dict(Counter(labels_for_stratum))})
    result = {"counts": dict(checked), "documents_with_observed_keyword_spam": len(known_spam),
              "known_page_exposure": exposures, "strata": inspected, "rates_percent": {}}
    for name, positive in [("gibberish_keyword_spam", "s"), ("all_clear_defects", "sfa")]:
        rates = {cap: estimated(strata, cap, positive) for cap in (None, 1, 3, 8)}
        # Paired within-frame bootstrap: resample reviewed docs within strata and
        # centers within each doc. Top ten are a document census; retain all ten.
        rng = random.Random(f"{PANEL_SEED}:uncertainty:{name}")
        diffs = {cap: [] for cap in (1, 3, 8)}
        for _ in range(600):
            sampled = {}
            for h, rows in strata.items():
                subset = rows if h == 0 else rng.choices(rows, k=len(rows))
                sampled[h] = [(n, rng.choices(lab, k=len(lab))) for n,lab in subset]
            uniform = estimated(sampled, None, positive)
            for cap in diffs:
                diffs[cap].append(estimated(sampled, cap, positive)-uniform)
        result["rates_percent"][name] = {"uniform": round(rates[None], 2), **{
            str(cap): {"capped": round(rates[cap],2), "delta_pct_points": round(rates[cap]-rates[None],2),
                       "bootstrap_delta_interval": interval(diffs[cap])[1:]} for cap in diffs}}
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--show-context", action="store_true")
    parser.add_argument("--review", type=Path)
    args = parser.parse_args()
    records = collect()
    if args.show_context:
        show_panel(records)
    if args.output:
        result = summary(records)
        if args.review:
            result["review"] = summarize_review(records, json.loads(args.review.read_bytes()))
        args.output.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
