"""Draw a reproducible sentence audit from a completed spam coverage scan."""

import argparse
from collections import Counter
import gzip
import hashlib
import json
import os
from pathlib import Path
import random


def load(path):
    return json.loads(path.read_bytes())


def draw(frame, seed, excluded_rows, count, audit_patterns=False, reference=None, source_evidence=None,
         translation_screen=False, translation_scopes=None, recovery=None):
    outcomes_path = frame / "outcomes.json"
    outcomes = load(outcomes_path)
    frozen = load(frame / "frozen.json")
    if load(frame / "receipt.json")["frozen"] != frozen:
        raise ValueError("Scan receipt and frozen configuration disagree")
    population = sorted(
        (page["row"], start, end)
        for page in outcomes.values()
        if page["row"] not in excluded_rows
        for start, end in page.get("entries", ())
    )
    if len(set(population)) != len(population):
        raise ValueError("The scan contains duplicate sentence offsets")
    paths = sorted(frame.glob("scan-*.json.gz"))
    outcome_digest = hashlib.sha256(outcomes_path.read_bytes()).hexdigest()
    patterns = None
    if audit_patterns:
        import spam_audit_patterns

        patterns = spam_audit_patterns.AuditPatterns(load(reference) if reference else None, frozen["revision"])
    sources = None
    if source_evidence:
        import spam_source_evidence

        sources = spam_source_evidence.SourceEvidence(load(source_evidence), frozen["revision"])
    extra_screen = None
    source_screen = None
    source_lanes = {}
    translations = {}
    translator = None
    if translation_screen:
        import translation_quality

        translator = translation_quality.TranslationScreen(
            load(translation_scopes) if translation_scopes else None, frozen["revision"])
    if patterns or sources or translation_screen:
        eligible_rows = {row for row, _, _ in population}
        blocked = {}
        for page in source_pages(paths):
            row = page["row"]
            if row in eligible_rows:
                record = page["record"]
                if patterns and (marks := patterns.overlays(record["text"], record["url"])):
                    blocked[row] = marks
                if sources and (lane := sources.lane(record)):
                    source_lanes[row] = lane
                elif sources and recovery and recovery.accepts(record):
                    source_lanes[row] = "recovered_publisher_rejection"
                if translator and (not sources or row in source_lanes):
                    if marks := translator.overlays(record["text"], record["url"]):
                        translations[row] = marks
        removed = Counter()
        affected = set()
        accepted = []
        for row, start, end in population:
            matched = [reason for reason, spans in blocked.get(row, {}).items()
                       if any(start < hi and lo < end for lo, hi in spans)]
            if matched:
                removed.update(matched)
                affected.add(row)
            else:
                accepted.append((row, start, end))
        population = accepted
    if patterns:
        extra_screen = {
            "sha256": hashlib.sha256(Path(spam_audit_patterns.__file__).read_bytes()).hexdigest(),
            "reference_sha256": hashlib.sha256(reference.read_bytes()).hexdigest() if reference else None,
            "removed_sentences": dict(removed), "removed_source_rows": len(affected),
        }
    if sources:
        before = len(population)
        population = [span for span in population if span[0] in source_lanes]
        source_screen = {
            "sha256": hashlib.sha256(Path(spam_source_evidence.__file__).read_bytes()).hexdigest(),
            "scopes_sha256": hashlib.sha256(source_evidence.read_bytes()).hexdigest(),
            "removed_sentences": before - len(population),
            "retained_by_lane": dict(Counter(source_lanes[row] for row, _, _ in population)),
        }
        if recovery:
            source_screen["recovery"] = recovery.receipt()
    translation_receipt = None
    if translation_screen:
        removed = Counter()
        accepted = []
        for row, start, end in population:
            marks = translations.get(row, {})
            matched = [reason for reason, spans in marks.items()
                       if any(start < hi and lo < end for lo, hi in spans)]
            if matched:
                removed.update(matched)
            else:
                accepted.append((row, start, end))
        translation_receipt = {
            "files_sha256": translation_quality.fingerprint(),
            "scope_sha256": hashlib.sha256(translation_scopes.read_bytes()).hexdigest() if translation_scopes else None,
            "removed_sentences": len(population) - len(accepted),
            "removed_by_reason": dict(removed),
        }
        population = accepted
    if len(population) < count:
        raise ValueError(f"Only {len(population)} eligible sentences for a draw of {count}")
    selected = random.Random(seed).sample(population, count)
    pending = {row for row, _, _ in selected}
    records = {}
    for page in source_pages(paths):
        if page["row"] in pending:
            records[page["row"]] = page["record"]
            pending.remove(page["row"])
        if not pending:
            break
    if pending:
        raise ValueError(f"Missing original records for {len(pending)} drawn pages")
    sentences = []
    for index, (row, start, end) in enumerate(selected, 1):
        record = records[row]
        source = record["text"]
        if not 0 <= start < end <= len(source):
            raise ValueError(f"Invalid sentence offsets for row {row}")
        sentences.append({
            "index": index, "row": row, "start": start, "end": end,
            "url": record["url"], "dump": record["dump"], "text": source[start:end],
            "before": source[max(0, start - 120):start], "after": source[end:end + 120],
        })
        if sources:
            sentences[-1]["source_lane"] = source_lanes[row]
    receipt = {
        "frame": str(frame.resolve()), "frozen": frozen, "seed": seed,
        "outcomes_sha256": outcome_digest,
        "excluded_rows": sorted(excluded_rows), "population": len(population),
        "unique_source_rows": len(records), "extra_screen": extra_screen,
        "source_screen": source_screen, "sentences": sentences,
    }
    if translation_receipt is not None:
        receipt["translation_screen"] = translation_receipt
    return receipt


def source_pages(paths):
    for path in paths:
        with gzip.open(path, "rt", encoding="utf-8") as checkpoint:
            yield from json.load(checkpoint)["pages"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("frame", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--count", type=int, default=500)
    parser.add_argument("--exclude-draw", action="append", type=Path, default=[])
    parser.add_argument("--exclude-pages", action="append", type=Path, default=[])
    parser.add_argument("--audit-patterns", action="store_true")
    parser.add_argument("--reference", type=Path)
    parser.add_argument("--source-evidence", type=Path)
    parser.add_argument("--translation-screen", action="store_true")
    parser.add_argument("--translation-scopes", type=Path)
    parser.add_argument("--recover-source-below-risk", type=int)
    args = parser.parse_args()
    if args.count <= 0:
        parser.error("The sentence count must be positive")
    if args.reference and not args.audit_patterns:
        parser.error("--reference needs --audit-patterns")
    if args.translation_scopes and not args.translation_screen:
        parser.error("--translation-scopes needs --translation-screen")
    recovery = None
    if args.recover_source_below_risk is not None:
        if not args.source_evidence or not args.audit_patterns:
            parser.error("--recover-source-below-risk needs --source-evidence and --audit-patterns")
        from spam_precision_policy import SourceRecovery
        recovery = SourceRecovery(args.recover_source_below_risk)
    excluded = {item["row"] for path in args.exclude_draw for item in load(path)["sentences"]}
    for path in args.exclude_pages:
        excluded.update(load(path))
    receipt = draw(args.frame, args.seed, excluded, args.count, args.audit_patterns,
                   args.reference, args.source_evidence, args.translation_screen, args.translation_scopes, recovery)
    descriptor = os.open(args.output, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as output:
        json.dump(receipt, output, ensure_ascii=False, indent=2)
        output.write("\n")
    print(f"{len(receipt['sentences'])} sentences, {receipt['unique_source_rows']} source rows, "
          f"{receipt['population']} eligible sentences")


if __name__ == "__main__":
    main()
