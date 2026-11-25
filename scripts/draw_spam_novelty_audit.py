"""Draw private panels for finding patterns missed by the spam specialists."""

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import random

from draw_spam_precision_audit import RelatedSources, rejection_population, site_host
from draw_spam_sentence_audit import load, source_pages
from selection_manifest import _publish
from spam_audit_patterns import AuditPatterns
from spam_source_evidence import SourceEvidence
from spam_specialists import receipt, specialist_overlays
from word_salad_filter import normalize


def text_key(text):
    value = "".join(normalize(text).split())
    return value if len(value) >= 20 else ""


def draw(frame, references, scopes, offers, earlier, seed, count, *,
         passed=False, group_limit=2, regional=None, copies=None, reprints=None, family=None,
         recall=None, supplemental_recall=None, model_flagged=False):
    if supplemental_recall is not None and recall is None:
        raise ValueError("A supplemental scorer requires the main fallback model")
    if recall is not None and family is None:
        raise ValueError("The general scorer requires a named-family screen before fallback")
    frozen = load(frame / "frozen.json")
    if frozen != load(frame / "receipt.json")["frozen"] or "source_evidence" in frozen:
        raise ValueError("Expected an intact scan before the publisher check")
    revision = frozen["revision"]
    patterns = AuditPatterns(references, revision)
    sources = SourceEvidence(scopes, revision)
    rejected = list(rejection_population(frame, patterns, sources))
    paths = sorted(frame.glob("scan-*.json.gz"))
    pairs = load(frame / "discovery-pairs.json")
    records = {p["row"]: p["record"] for p in source_pages(paths) if "record" in p}
    findings = {} if passed else specialist_overlays(records, pairs, offers, include_review=True)
    regional_findings = {}
    copy_findings = {}
    if regional is not None:
        if regional.revision != revision:
            raise ValueError("Regional witnesses must use the frame's source revision")
        regional_findings = regional.overlays({row: record for row, _, _, _, record in rejected})
    if copies is not None:
        if copies.revision != revision:
            raise ValueError("Campaign witnesses must use the frame's source revision")
        copy_findings = copies.overlays({row: record for row, _, _, _, record in rejected})
    reprint_findings = reprints.overlays({row: record for row, _, _, _, record in rejected}) if reprints else {}
    rejected_ids = {(row, start, end) for row, start, end, _, _ in rejected}
    if passed:
        pool = [(p["row"], start, end, (), records[p["row"]])
                for p in load(frame / "outcomes.json").values()
                for start, end in p.get("entries", ())
                if (p["row"], start, end) not in rejected_ids]
    else:
        pool = rejected

    groups = RelatedSources()
    for pair in pairs:
        left, right = pair["a"], pair["b"]
        groups.join(f"page:{left['row']}", f"page:{right['row']}")
        for side in (left, right):
            if host := side["host"].lower().rstrip(".").removeprefix("www."):
                groups.join(f"page:{side['row']}", f"host:{host}")
    for row, start, end, _, record in pool:
        node = f"page:{row}"
        if host := site_host(record["url"]):
            groups.join(node, f"host:{host}")
        if shape := text_key(record["text"][start:end]):
            groups.join(node, f"sentence:{hashlib.sha256(shape.encode()).hexdigest()}")
    excluded_groups = {groups.root(f"host:{host}") for c in earlier if (host := site_host(c["url"]))}
    excluded_rows = {c["row"] for c in earlier}
    excluded_text = {key for c in earlier if (key := text_key(c["text"]))}
    eligible = []
    exclusions = Counter()
    for row, start, end, reasons, record in pool:
        group = groups.root(f"page:{row}")
        if row in excluded_rows or group in excluded_groups or text_key(record["text"][start:end]) in excluded_text:
            exclusions["earlier_review"] += 1
            continue
        if any(start < hi and lo < end for spans in findings.get(row, {}).values() for lo, hi in spans):
            exclusions["known_specialist_evidence"] += 1
            continue
        if any(start < hi and lo < end for spans in regional_findings.get(row, {}).values() for lo, hi in spans):
            exclusions["regional_campaign_evidence"] += 1
            continue
        if any(start < hi and lo < end for spans in copy_findings.get(row, {}).values() for lo, hi in spans):
            exclusions["confirmed_campaign_copy"] += 1
            continue
        if any(start < hi and lo < end for lo, hi in reprint_findings.get(row, ())):
            exclusions["corroborated_reprint_format"] += 1
            continue
        eligible.append((row, start, end, reasons, record, group))

    family_counts = Counter()
    if family is not None:
        family_flags = family.flags([entry[:5] for entry in eligible])
        family_counts.update(name for names in family_flags.values() for name in names)
        exclusions["family_specialist_review"] = len(family_flags)
        eligible = [entry for entry in eligible if entry[:3] not in family_flags]

    if recall is not None:
        unrouted = [entry[:5] for entry in eligible if not family.applies(entry[4])]
        scores = recall.scores(unrouted)
        review_ids = {key for key, value in scores.items() if value >= recall.threshold}
        exclusions["recall_model_review"] = len(review_ids)
        if supplemental_recall is not None:
            remaining_unrouted = [entry for entry in unrouted if entry[:3] not in review_ids]
            extra_scores = supplemental_recall.scores(remaining_unrouted)
            extra_ids = {key for key, value in extra_scores.items()
                         if value >= supplemental_recall.threshold}
            exclusions["supplemental_recall_review"] = len(extra_ids)
            review_ids.update(extra_ids)
        eligible = [entry for entry in eligible if (entry[:3] in review_ids) == model_flagged]

    groups_used, rows_used, cases = Counter(), set(), []
    for row, start, end, reasons, record, group in random.Random(seed).sample(eligible, len(eligible)):
        if row in rows_used or groups_used[group] >= group_limit:
            continue
        rows_used.add(row)
        groups_used[group] += 1
        text = record["text"]
        cases.append({"index": len(cases) + 1, "row": row, "group": group,
                      "url": record["url"], "start": start, "end": end, "reasons": reasons,
                      "text": text[start:end], "before": text[max(0, start - 270):start],
                      "after": text[end:end + 270], "head": text[:220], "tail": text[-220:]})
        if len(cases) == count:
            break
    if len(cases) != count:
        raise ValueError(f"Only {len(cases)} of {count} cases available from {len(eligible)} eligible occurrences")
    return {
        "frame": str(frame.resolve()), "revision": revision, "seed": seed,
        "lane": ("model_flagged_rejected" if model_flagged else
                 "passed" if passed else "unexplained_rejected"), "pool": len(pool),
        "eligible": len(eligible), "groups": len(groups_used), "group_cap": group_limit,
        "exclusions": dict(exclusions), "specialists": receipt(),
        "regional_campaigns": regional.receipt() if regional is not None else None,
        "campaign_copies": copies.receipt() if copies is not None else None,
        "reprint_campaigns": reprints.receipt() if reprints is not None else None,
        "family_review": family.receipt() if family is not None else None,
        "family_review_counts": dict(family_counts),
        "recall_model": recall.receipt() if recall is not None else None,
        "supplemental_recall_model": supplemental_recall.receipt() if supplemental_recall else None,
        "outcomes_sha256": hashlib.sha256((frame / "outcomes.json").read_bytes()).hexdigest(),
        "cases": cases,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("frame", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--references", type=Path, required=True)
    parser.add_argument("--source-scopes", type=Path, required=True)
    parser.add_argument("--offers", type=Path, required=True)
    parser.add_argument("--earlier", type=Path, action="append", default=[])
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--count", type=int, default=500)
    parser.add_argument("--group-cap", type=int, default=2)
    parser.add_argument("--passed", action="store_true")
    parser.add_argument("--regional-witnesses", type=Path, help="Corroborated examples of regional prose campaigns")
    parser.add_argument("--regional-archive", type=Path, help="Local cache index for corroborating regional siblings")
    parser.add_argument("--copy-witnesses", type=Path, help="Previously reviewed spam passages and surrounding text")
    parser.add_argument("--reprint-archive", type=Path, help="Local archive of reprint format witnesses")
    parser.add_argument("--family-review", type=Path, help="Frozen scorers restricted to named spam families")
    parser.add_argument("--family-margin", type=float, default=1, help="Scale the frozen review thresholds")
    parser.add_argument("--family-margin-for", nargs=2, action="append", default=[],
                        metavar=("FAMILY", "FACTOR"), help="Scale one named family's review threshold")
    parser.add_argument("--recall-model", type=Path, help="Fallback scorer for passages outside every family")
    parser.add_argument("--model-flagged", action="store_true", help="Draw from the scorer's added flags")
    parser.add_argument("--recall-threshold", type=float, help="Override the model's default review threshold")
    parser.add_argument("--supplemental-recall-model", type=Path,
                        help="Score passages still unflagged outside every named family")
    parser.add_argument("--supplemental-recall-threshold", type=float,
                        help="Override the supplemental model's review threshold")
    args = parser.parse_args()
    if args.count < 1 or args.group_cap < 1:
        parser.error("Count and group cap must be positive")
    if (args.passed and args.recall_model or
            (args.model_flagged or args.recall_threshold is not None) and not args.recall_model):
        parser.error("Model options require a recall model and a rejected pool")
    if args.supplemental_recall_model and not args.recall_model:
        parser.error("The supplemental scorer requires --recall-model")
    if args.supplemental_recall_threshold is not None and not args.supplemental_recall_model:
        parser.error("A supplemental threshold requires --supplemental-recall-model")
    if args.recall_model and not args.family_review:
        parser.error("The general scorer requires --family-review before fallback")
    if args.regional_archive and not args.regional_witnesses:
        parser.error("A regional archive requires --regional-witnesses")
    if (args.family_margin != 1 or args.family_margin_for) and not args.family_review:
        parser.error("A family margin requires --family-review")
    regional = None
    copies = None
    family = None
    reprints = None
    if args.passed and (args.regional_witnesses or args.copy_witnesses or args.reprint_archive or args.family_review):
        parser.error("Campaign exclusions apply only to the rejected pool")
    if args.regional_witnesses:
        from spam_regional_specialist import RegionalCampaignScreen

        regional = RegionalCampaignScreen(args.regional_witnesses, args.regional_archive)
    if args.copy_witnesses:
        from spam_recall_witnesses import ReviewedCampaignCopies

        copies = ReviewedCampaignCopies(args.copy_witnesses)
    if args.reprint_archive:
        from spam_reprint_specialist import ReprintCampaignScreen

        reprints = ReprintCampaignScreen(args.reprint_archive)
    if args.family_review:
        from spam_family_review import FamilyReview

        try:
            overrides = {name: float(value) for name, value in args.family_margin_for}
            family = FamilyReview(args.family_review, args.family_margin, overrides)
        except ValueError as exc:
            parser.error(str(exc))
    recall = None
    supplemental_recall = None
    if args.recall_model:
        from spam_recall_model import RecallModel

        recall = RecallModel(args.recall_model, args.recall_threshold)
        if args.supplemental_recall_model:
            supplemental_recall = RecallModel(args.supplemental_recall_model, args.supplemental_recall_threshold)
    earlier = []
    for prior in args.earlier:
        prior_draw = load(prior)
        earlier.extend(prior_draw["cases"] if "cases" in prior_draw else prior_draw["sentences"])
    report = draw(args.frame, load(args.references), load(args.source_scopes),
                  load(args.offers)["offers"], earlier, args.seed, args.count,
                  passed=args.passed, group_limit=args.group_cap, regional=regional, copies=copies, recall=recall,
                  reprints=reprints, family=family, supplemental_recall=supplemental_recall,
                  model_flagged=args.model_flagged)
    report["input_sha256"] = {
        str(path): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in (args.references, args.source_scopes, args.offers, *args.earlier)
    }
    _publish(args.output, (json.dumps(report, ensure_ascii=False) + "\n").encode())
    print(json.dumps({k: v for k, v in report.items() if k != "cases"}, indent=2))


if __name__ == "__main__":
    main()
