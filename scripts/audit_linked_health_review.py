"""Measure source-level cost of the optional linked health account rule, with private blind review."""

import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import random
import re
import unicodedata

import audit_correspondence_review as previous
from audit_source_qualification import Source, private_review
import correspondence_review
import linked_health_review as rule
from passage_methods import source_fragments
import personal_source_review
import source_qualification
import source_snapshot
import youth_source_review
from projected_parquet import ProjectedShardReader

SEED = 20261119648
SHARDS = 16
SPORT = re.compile(
    r"ランニング|ジョギング|トレーニング|マラソン|スポーツ|フィットネス|筋トレ|運動"
)
MILD = re.compile(r"痛み|痛い|痛く|痛め|疲れ|違和感|だる|筋肉痛|こり|コリ|張り")


def traces(text):
    linked = bool(rule.SIGNED.search(text))
    body = bool(rule.REGION.search(text))
    clinical = bool(rule.CLINICAL_EVENT.search(text) or rule.FUNCTION.search(text))
    if linked and body and clinical:
        yield "linked_function_or_treatment"
    if linked and body and SPORT.search(text) and MILD.search(text):
        yield "sport_and_ordinary_discomfort"
    if (
        linked
        and (previous.TECH.search(text) or correspondence_review.QA.search(text))
        and (body or clinical)
    ):
        yield "technical_or_questions"
    if (
        (previous.FICTION.search(text) or previous.EDUCATION.search(text))
        and clinical
        and body
    ):
        yield "public_educational_or_fiction"


def run():
    old = {(sh.number, g) for sh, g in previous.independent_groups()}
    groups = previous.independent_groups(SEED, SHARDS, old)

    def scan(pair):
        sh, g = pair
        counts = Counter()
        pools = defaultdict(list)
        with ProjectedShardReader(sh) as data:
            for row, rec in data.rows(g, ("text",)):
                source = rec["text"]
                text = unicodedata.normalize("NFKC", source)
                counts["source_documents"] += 1
                prior = (
                    source_qualification.qualifies_source(source)
                    and not youth_source_review.needs_youth_privacy_review(source)
                    and not personal_source_review.needs_personal_source_review(source)
                    and not correspondence_review.referrals(source).intersection(
                        ("youth_first_person_health", "youth_personal_correspondence")
                    )
                )
                counts["qualified_prior"] += prior
                positive = rule.needs_linked_health_review(source)
                counts["additional"] += prior and positive
                counts["already_held"] += positive and not prior
                cats = list(traces(text))
                for cat in cats:
                    counts["all/" + cat] += 1
                    counts["qualified/" + cat] += prior
                    counts["extra/" + cat] += positive and prior
                if positive:
                    cats = ["positive_new" if prior else "positive_upstream_held"]
                if not positive and not prior:
                    continue
                for cat in cats:
                    rank = hashlib.sha256(f"{SEED}:{cat}:{row}".encode()).digest()
                    items = pools[cat]
                    if len(items) < 24 or rank < items[-1][0]:
                        items.append((rank, row, source))
                        items.sort(key=lambda e: e[0])
                        del items[24:]
        return counts, pools

    combined = Counter()
    pools = defaultdict(list)
    with ThreadPoolExecutor(max_workers=3) as threads:
        for counts, pool in threads.map(scan, groups):
            combined.update(counts)
            for cat, items in pool.items():
                pools[cat].extend(items)
    used = set()
    sources = {}
    samples = []
    for cat in sorted(pools, key=lambda k: (not k.startswith("positive"), k)):
        take = 24 if cat.startswith("positive") else 5
        n = 0
        for _, row, source in sorted(pools[cat]):
            if row in used:
                continue
            parts = list(source_fragments(source))
            if not parts:
                continue
            signals = (rule.FUNCTION, rule.CLINICAL_EVENT, MILD, rule.REGION)
            # Look at the health-bearing portion with its page context. The
            # reviewer sees neither the selection reason nor a source locator.
            ix = max(
                range(len(parts)),
                key=lambda i: tuple(bool(rx.search(parts[i].text)) for rx in signals)
                + (-i,),
            )
            used.add(row)
            sources[row] = Source(parts, [ix], [], True, ())
            samples.append((cat, row, ix))
            n += 1
            if n == take:
                break
    random.Random(SEED + 1).shuffle(samples)
    return combined, sources, samples


def aggregate(counts, samples, labels):
    result = defaultdict(Counter)
    if labels is not None:
        if set(labels) - set("GFDLU") or len(labels) != len(samples):
            raise ValueError("Expected one verdict per source")
        for (cat, _, _), l in zip(samples, labels):
            result[cat][l] += 1
    return {
        "seed": SEED,
        "shards": SHARDS,
        "source_revision": source_snapshot.REVISION,
        "rule_sha256": hashlib.sha256(Path(rule.__file__).read_bytes()).hexdigest(),
        "counts": dict(sorted(counts.items())),
        "draw": dict(sorted(Counter(x[0] for x in samples).items())),
        "verdicts": dict(sorted(result.items())),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--review", action="store_true")
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    counts, sources, samples = run()
    verdicts = (
        private_review(
            sources, samples, signals=(rule.FUNCTION, rule.CLINICAL_EVENT, rule.SIGNED)
        )
        if args.review
        else None
    )
    data = (
        json.dumps(aggregate(counts, samples, verdicts), ensure_ascii=False, indent=2)
        + "\n"
    )
    if args.report:
        args.report.write_text(data, encoding="utf-8")
    else:
        print(data, end="")
