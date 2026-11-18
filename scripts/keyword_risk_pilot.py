"""Compare the page-recurrence experiment with equal-volume random sentence omission."""

import argparse
import json
import random
import re
from collections import Counter, defaultdict
from pathlib import Path
from urllib.parse import urlsplit

from compare_selection import evaluate_row, spellings
from document_cap_pilot import interval
from fineweb_pilot import POPULATION, REVISION
from source_snapshot import selected_rows
from thinning_pilot import MARKERS


FAMILIES = ("kanji", "kanji_pairs", "katakana")
TOPIC_TERMS = {
    "health": r"患者|治療|診療|症状|医薬品|病院",
    "software": r"ソフトウェア|プログラム|アプリ|サーバー|設定画面",
    "finance": r"融資|投資|ローン|金融|保険|不動産|マンション",
    "travel": r"宿泊|観光|旅行|旅館|ホテル",
    "food": r"料理|レシピ|食材|メニュー|レストラン",
    "adult": r"官能|アダルト|エロ|セックス|熟女|人妻",
}
PROBES = {**MARKERS, **{f"topic_{k}": re.compile(v) for k, v in TOPIC_TERMS.items()}}
SEEDS = (20261119305, 20261119306)
REPEATS = 100


def frame(seed):
    blocks = random.Random(seed).sample(range(POPULATION // 32), 10)
    return [b * 32 + i for b in blocks for i in range(32)]


def audit(seed, rows=selected_rows, show=False):
    observations, hosts, affected = [], {}, []
    population_docs = [Counter() for _ in FAMILIES]
    retained_docs = [Counter() for _ in FAMILIES]
    for d, rec in rows(frame(seed), columns=("text", "url")):
        f, masks = evaluate_row(rec)
        base, screened = masks["bounded"], masks["keyword_screened"]
        removed = base - screened
        if removed:
            if removed != base:
                raise ValueError("Expected a page-level omission")
            affected.append([d, len(removed)])
            if show:
                chosen = random.Random(d + 3187).sample(sorted(removed), min(4, len(removed)))
                print(seed, d, len(base), " | ".join(f[i].text[:75] for i in chosen), flush=True)
        hosts[d] = urlsplit(rec["url"]).hostname
        local = [set() for _ in FAMILIES]
        for i in sorted(base):
            forms = spellings(f[i].text)
            markers = {k for k, pattern in PROBES.items() if pattern.search(f[i].text)}
            observations.append((d, i in removed, forms, markers))
            for group, found in zip(local, forms):
                group.update(found)
        for all_docs, after_docs, forms in zip(population_docs, retained_docs, local):
            all_docs.update(forms)
            if screened:
                after_docs.update(forms)
    supported = [{w for w, count in counter.items() if count >= 5} for counter in population_docs]
    def measure(indices):
        unique = [set() for _ in FAMILIES]
        docs, by_marker, hosts_by_topic = set(), Counter(), defaultdict(set)
        for j in indices:
            d, _, forms, probes = observations[j]
            docs.add(d)
            for family, forms_here in zip(unique, forms):
                family.update(forms_here)
            by_marker.update(probes)
            for probe in probes:
                if probe.startswith("topic_"):
                    hosts_by_topic[probe].add(hosts[d])
        return {"documents": len(docs), "hosts": len({hosts[d] for d in docs}), **by_marker,
                **{f"{k}_hosts": len(h) for k, h in hosts_by_topic.items()},
                **{f"{k}_types": len(u) for k, u in zip(FAMILIES, unique)},
                **{f"{k}_supported": len(u & v) for k, u, v in zip(FAMILIES, unique, supported)}}
    all_ids = range(len(observations))
    keep = [j for j in all_ids if not observations[j][1]]
    before = measure(all_ids)
    after = measure(keep)
    rng = random.Random(seed + 290913)
    reference = [measure(rng.sample(all_ids, len(keep))) for _ in range(REPEATS)]
    return {"seed": seed, "source_documents": len(frame(seed)), "eligible_sentences": len(all_ids),
            "retained_sentences": len(keep), "omitted_pages": sorted(affected),
            "shared_spelling_support": {
                name: {"initially_in_five_or_more": len(group),
                       "now_in_fewer_than_three": sum(after_docs[w] < 3 for w in group),
                       "now_in_exactly_one": sum(after_docs[w] == 1 for w in group)}
                for name, group, after_docs in zip(FAMILIES, supported, retained_docs)},
            "measures": {k: {"before": before.get(k, 0), "after": after.get(k, 0),
                             "uniform_mean_lower_upper": interval([x.get(k, 0) for x in reference])}
                         for k in sorted(set(before) | set(PROBES))}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--show-omitted", action="store_true")
    args = parser.parse_args()
    results = {"revision": REVISION, "uniform_repeats": REPEATS, "frames": [
        audit(seed, show=args.show_omitted) for seed in SEEDS]}
    args.output.write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf8")


if __name__ == "__main__":
    main()
