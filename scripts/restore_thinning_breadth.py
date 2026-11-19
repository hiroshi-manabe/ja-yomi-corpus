"""Restore cross-site lexical coverage to the registered 60-group guided sentence draw."""
import argparse
from collections import Counter, defaultdict
import hashlib
import heapq
import json
from pathlib import Path
import random

import production_lexical_thinning as study
import selection_manifest as manifest


REGISTERED = study.ROOT / "docs/production-lexical-thinning-first60.json"
REGISTERED_SHA = "71be568338c792b8958e4d0ef5f926be9164a2b6582c391c90f3c74489b48f44"
SITE_FLOOR = 4
FAMILIES = ("kanji", "katakana", "cue")
NAMED = tuple("follow_up_spelling/" + term for term in ("日本語入力", "漢字変換", "映画祭"))


def keys(center):
    for family, counts in zip(FAMILIES[:2], center.features.counts, strict=True):
        for term in counts:
            yield family, term
    for cue in center.features.markers:
        yield "cue", cue


def site_support(centers, terms, indices):
    support = defaultdict(set)
    for i in indices:
        site = centers[i].site
        for term in terms[i]:
            sites = support[term]
            if site is not None:
                sites.add(site)
    return support


def restore(centers, terms, guided, floors):
    """Greedily add the largest current gain; ties follow the verified source order."""
    kept = set(guided)
    support = site_support(centers, terms, kept)

    def gain(i):
        site = centers[i].site
        if site is None:
            return 0
        return sum(len(support[t]) < floors[t] and site not in support[t] for t in terms[i])

    # A gain only decreases. Refresh a stale heap entry before committing its center.
    heap = []
    for i in range(len(centers)):
        if i not in kept and (n := gain(i)):
            heap.append((-n, i))
    heapq.heapify(heap)
    while heap:
        previous, i = heapq.heappop(heap)
        current = gain(i)
        if current == 0:
            continue
        if current != -previous:
            heapq.heappush(heap, (-current, i))
            continue
        kept.add(i)
        for t in terms[i]:
            support[t].add(centers[i].site)
    return kept


def support_metrics(original, support):
    metrics = Counter()
    for key, sites in original.items():
        now = support.get(key, set())
        if not now <= sites:
            raise ValueError("Unexpected site outside original support")
        floor = min(SITE_FLOOR, len(sites))
        deficit = max(0, floor - len(now))
        family = key[0]
        metrics[family + "/original_features"] += 1
        metrics[family + "/features_below_floor"] += bool(deficit)
        metrics[family + "/missing_site_slots"] += deficit
        metrics[family + "/form_site_pairs"] += len(now)
    for cue in NAMED:
        metrics["named/" + cue + "/sites"] = len(support.get(("cue", cue), ()))
    return dict(metrics)


def matched_draws(group_indices, chosen):
    for trial in range(study.CONTROLS):
        sample = set()
        for g, indices in enumerate(group_indices):
            k = sum(i in chosen for i in indices)
            # Reuse the registered independent control streams at the new group volumes.
            rng = random.Random(f"precision-thinning:{study.pilot.DRAW_SEED}:{g}:uniform:{trial}")
            sample.update(rng.sample(indices, k))
        yield sample


def vocabulary(groups, references):
    result = []
    for parity in (0, 1):
        training = [c for group in groups[1-parity::2] for c in group]
        prof = study.profiles(training)
        result.append([sorted(study.pilot.fit(p, r)) for p, r in zip(prof, references, strict=True)])
    return result


def assessment(groups, references, registered):
    guided_centers, original_controls, folds = study.draws(groups, references)
    if folds != registered["folds"]:
        raise ValueError("Original held-out draw differs from the registered result")
    del original_controls
    centers = [c for group in groups for c in group]
    found = {id(c) for c in guided_centers}
    guided = {i for i, c in enumerate(centers) if id(c) in found}
    if len(guided) != len(guided_centers) or len(centers) != len({id(c) for c in centers}):
        raise ValueError("Guided occurrence identities do not match the original population")
    all_indices = range(len(centers))
    terms = [tuple(keys(c)) for c in centers]
    original = site_support(centers, terms, all_indices)
    repaired = restore(centers, terms, guided, {t: min(SITE_FLOOR, len(s)) for t, s in original.items()})
    if not guided <= repaired:
        raise ValueError("A guided sentence was lost")
    group_indices = []
    start = 0
    for group in groups:
        group_indices.append(range(start, start + len(group)))
        start += len(group)
    fold_vocabs = vocabulary(groups, references)
    pooled_vocab = [sorted(t for t, n in ref.documents.items() if n >= 5) for ref in references]

    def measure(indices):
        support = site_support(centers, terms, indices)
        metrics = support_metrics(original, support)
        selected = [centers[i] for i in sorted(indices)]
        metrics.update(sentences=len(indices), documents=len({c.row for c in selected}),
                       sites=len({c.site for c in selected if c.site is not None}))
        prof = study.profiles(selected)
        for j, name in enumerate(FAMILIES[:2]):
            metrics["fixed_reference_tv/" + name] = study.pilot.distance(prof[j], references[j], pooled_vocab[j])
        for parity in (0, 1):
            prof = study.profiles([centers[i] for group in group_indices[parity::2] for i in group if i in indices])
            for j, name in enumerate(FAMILIES[:2]):
                metrics[f"heldout_tv/{parity}/{name}"] = study.pilot.distance(prof[j], references[j], fold_vocabs[parity][j])
        return metrics

    before, initial, after = [measure(indices) for indices in (all_indices, guided, repaired)]
    if any(after[family + "/features_below_floor"] for family in FAMILIES):
        raise ValueError("Failed independent site-floor recount")
    for arm, expected in ((before, "original"), (initial, "guided")):
        for name in FAMILIES[:2]:
            if arm["fixed_reference_tv/" + name] != registered["metrics"][name + "/fixed_reference_tv"][expected]:
                raise ValueError("Original fixed-reference comparison differs")
        for cue in NAMED:
            if arm["named/" + cue + "/sites"] != registered["metrics"]["cue/" + cue + "/sites"][expected]:
                raise ValueError("Original named spelling site counts differ")
    control_stats = [measure(control) for control in matched_draws(group_indices, repaired)]
    if any(s["sentences"] != len(repaired) for s in control_stats):
        raise ValueError("Control volume differs")
    return {
        "restored": len(repaired) - len(guided), "remaining_thinned": len(centers) - len(repaired),
        "membership_bitmask_sha256_in_verified_source_order": {
            name: hashlib.sha256(bytes(i in arm for i in all_indices)).hexdigest()
            for name, arm in (("guided", guided), ("repaired", repaired))},
        "metrics": {k: {"original": v, "guided": initial[k], "repaired": after[k],
                        "uniform_at_repaired_size": study.summary([s[k] for s in control_stats])}
                    for k, v in sorted(before.items())},
    }


def run(precision, masks, core):
    raw = REGISTERED.read_bytes()
    if hashlib.sha256(raw).hexdigest() != REGISTERED_SHA:
        raise ValueError("Unexpected original thinning receipt")
    registered = json.loads(raw)
    refs = study.references(core)
    groups, counts, binding = study.read_groups(precision, masks)
    if counts != registered["source_counts"] or binding != registered["source_and_filtered_membership_sha256"]:
        raise ValueError("Original population or source membership differs")
    return {
        "format": "ja-yomi-corpus/bccwj-guided-site-floor-v1", "original_report_sha256": REGISTERED_SHA,
        "reference_zip_sha256": study.CORE_SHA, "source_and_filtered_membership_sha256": binding,
        "site_floor": SITE_FLOOR, "control_draws": study.CONTROLS,
        "repair": "Greatest number of unmet feature-site slots gained, ties in verified original sentence order",
        "control_unit": "sentences, uniform without replacement at the repaired size of each of the 60 groups",
        **assessment(groups, refs, registered),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("precision", type=Path)
    parser.add_argument("line_wrap_masks", type=Path)
    parser.add_argument("--bccwj-core", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = run(args.precision, args.line_wrap_masks, args.bccwj_core)
    manifest._publish(args.output, manifest.canonical(result) + b"\n")
