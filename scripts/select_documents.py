"""Select Japanese sentences from a bounded local batch using structural quality, spam and fluency checks."""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from contextlib import nullcontext
import hashlib
from itertools import chain, islice
import json
import multiprocessing
from pathlib import Path
import sys


DOCUMENT_WINDOW_SIZE = 20
DOCUMENT_WINDOW_SEED = 20261126


def sample_document_windows(sentences):
    """Choose one fixed-seed window from each document's ordered eligible sentences."""
    by_document = defaultdict(list)
    for sentence in sentences:
        by_document[sentence["id"]].append(sentence)
    selected = []
    for identifier, rows in by_document.items():
        rows.sort(key=lambda row: (row["start"], row["end"]))
        last_start = max(0, len(rows) - DOCUMENT_WINDOW_SIZE)
        key = hashlib.sha256(f"ja-yomi-document-window:{DOCUMENT_WINDOW_SEED}:{identifier}".encode()).digest()
        start = int.from_bytes(key, "big") % (last_start + 1)
        selected.extend(rows[start:start + DOCUMENT_WINDOW_SIZE])
    return selected


def checked_documents(documents):
    from source_snapshot import POPULATION
    rows, ids, used = [], set(), set()
    for position, item in enumerate(documents, start=1):
        if (not isinstance(item, dict) or not isinstance(item.get("id"), str) or not item["id"]
                or not isinstance(item.get("text"), str) or not isinstance(item.get("url", ""), str)):
            raise ValueError(f"Document {position} needs a unique string id, string text and optional string url")
        if "fineweb2_row" in item:
            row = item["fineweb2_row"]
            if type(row) is not int or not 0 <= row < POPULATION:
                raise ValueError(f"Invalid original FineWeb2 row in document {position}")
        else:
            # Local identifiers occupy a disjoint range. Hash ranks survive input reordering.
            key = hashlib.sha256(b"ja-yomi-local-id\0" + item["id"].encode()).digest()[:8]
            row = int.from_bytes(key, "big") | (1 << 63)
        if item["id"] in ids or row in used:
            raise ValueError(f"Repeated document ID or row identity at document {position}")
        ids.add(item["id"])
        used.add(row)
        rows.append((row, {"id": item["id"], "text": item["text"], "url": item.get("url", "")}))
    return rows


def spam_contexts(rows):
    """Center the context scorers on every raw fragment before sentence-quality filtering."""
    from passage_methods import source_fragments

    for row, record in rows:
        text = record["text"]
        spans = [(part.start, part.end) for part in source_fragments(text)]
        if not spans and text.strip():
            spans = [(0, len(text))]
        for start, end in spans:
            yield row, start, end, "", record


def context_batches(records):
    contexts = spam_contexts(records.items())
    while batch := list(islice(contexts, 512)):
        yield batch


def initialize_spam_worker(family, unrouted, document):
    from threadpoolctl import threadpool_limits

    # Each process handles one batch at a time. Avoid nested native thread pools.
    threadpool_limits(limits=1)
    global spam_reviewers, document_model_dir, worker_encoder
    document_model_dir = document
    worker_encoder = None
    spam_reviewers = {"family": family, "unrouted": unrouted}


def score_spam_batch(task):
    stage, batch = task
    return spam_reviewers[stage].flags(batch)


def document_feature_batch(batch):
    from semantic_spam_study import Encoder
    from spam_document_review import document_features

    global worker_encoder
    if worker_encoder is None:
        worker_encoder = Encoder(document_model_dir / "ruri-v3-30m", threads=1)
    return document_features(batch, worker_encoder)


def bounded_map(executor, function, items, workers):
    # Keep queued source text bounded even for large inputs.
    while window := list(islice(items, 2 * workers)):
        yield from executor.map(function, window)


def batch_flags(records, reviewer, *, stage, executor, workers):
    batches = context_batches(records)
    if executor is None:
        yield from map(reviewer.flags, batches)
        return
    tasks = ((stage, batch) for batch in batches)
    yield from bounded_map(executor, score_spam_batch, tasks, workers)


def screen_documents(rows, *, word_salad=None, publisher_blocklist=None, spam_families=None,
                     locality_templates=None, unrouted_review=None, document_review=None, spam_workers=1):
    """Apply spam checks to full records and keep any scoped extraction marks for later."""
    from spam_publisher_blocklist import PublisherBlocklist

    blocklist = PublisherBlocklist() if publisher_blocklist is None else publisher_blocklist
    records = dict(rows)
    omitted = {}
    blocked_scopes = Counter()
    salad_pages = Counter()

    def omit(matches, stage):
        for row in matches:
            omitted[row] = stage
            del records[row]

    for row, record in rows:
        if scope := blocklist.match(record["url"]):
            omit((row,), "publisher_blocklist")
            blocked_scopes[scope] += 1
        elif word_salad is not None and (reason := word_salad.reason(record["text"], row=row)):
            omit((row,), "word_salad")
            salad_pages[reason] += 1

    extraction_marks = {}
    blocked_templates = {}
    if word_salad is not None and records:
        from assemble_selection import SEED
        from audit_spam_families import inspect, source_pairs
        from spam_coverage_gate import pair_overlays
        from spam_specialists import EXTRACTION_ONLY, blocking_spans, specialist_overlays

        witnesses = [item for row, record in sorted(records.items()) if (item := inspect(row, record, SEED))]
        pairs = source_pairs(witnesses, broad=True, target_rows={item["row"] for item in witnesses})
        lengths = {row: len(record["text"]) for row, record in records.items()}
        marks = specialist_overlays(records, pairs)
        for row, spans in pair_overlays(pairs, lengths).items():
            marks.setdefault(row, {})["corroborated-template-pair"] = sorted(spans)
        for row, reasons in marks.items():
            findings = blocking_spans(reasons, lengths[row])
            page_reasons = findings.keys() - EXTRACTION_ONLY
            if page_reasons:
                blocked_templates[row] = page_reasons
            elif findings:
                extraction_marks[row] = findings
        omit(blocked_templates, "lexical_templates")

    localities = locality_templates.overlays(records) if locality_templates is not None else {}
    omit(localities, "locality_templates")
    families_by_page = defaultdict(set)
    unrouted_pages = set()
    model_dir = None
    if spam_workers > 1 and document_review is not None:
        from spam_document_review import DocumentReview

        if type(document_review) is DocumentReview:
            model_dir = document_review.model_dir
    parallel = spam_workers > 1 and records and (
        spam_families is not None or unrouted_review is not None or model_dir is not None)
    pool = (ProcessPoolExecutor(max_workers=spam_workers, mp_context=multiprocessing.get_context("spawn"),
                                initializer=initialize_spam_worker, initargs=(spam_families, unrouted_review, model_dir))
            if parallel else nullcontext())
    with pool as executor:
        if spam_families is not None:
            for flags in batch_flags(records, spam_families, stage="family", executor=executor, workers=spam_workers):
                for (row, _, _), reasons in flags.items():
                    families_by_page[row].update(reasons)
            omit(families_by_page, "spam_families")
        if unrouted_review is not None:
            for flags in batch_flags(records, unrouted_review, stage="unrouted", executor=executor, workers=spam_workers):
                unrouted_pages.update(row for row, _, _ in flags)
            omit(unrouted_pages, "unrouted_spam")
        contexts = spam_contexts(records.items())
        if model_dir is not None and executor is not None:
            centers = document_review.centers(contexts)
            size = document_review.BATCH_SIZE
            batches = (centers[i:i + size] for i in range(0, len(centers), size))
            prepared = list(chain.from_iterable(bounded_map(executor, document_feature_batch, batches, spam_workers)))
            probabilities = document_review.probabilities(prepared)
            document_flags = {entry[0] for entry, values in zip(centers, probabilities, strict=True)
                              if document_review.matches(values)}
        else:
            document_flags = document_review.flagged_pages(contexts) if document_review is not None else set()
    omit(document_flags, "spam_document")

    source_forms = {}
    for row, record in records.items():
        if form := blocklist.source_form(record["url"]):
            source_forms[row] = form
            extraction_marks.setdefault(row, {})[form[0]] = [(0, len(record["text"]))]

    evidence = {
        "blocked_scopes": blocked_scopes, "salad_pages": salad_pages,
        "source_forms": source_forms,
        "blocked_templates": blocked_templates, "localities": localities,
        "families_by_page": families_by_page, "unrouted_pages": unrouted_pages, "document_flags": document_flags,
    }
    return records, omitted, extraction_marks, evidence


def select_documents(documents, models, *, campaign_references=None, word_salad=None, publisher_blocklist=None,
                     spam_families=None, locality_templates=None, unrouted_review=None, document_review=None,
                     spam_workers=1, document_window=False):
    """Return kept {id,start,end,text} occurrences and aggregate selection-stage counts."""
    import assemble_selection as assemble
    from passage_methods import source_fragments
    import quality_policy
    from spam_publisher_blocklist import PublisherBlocklist, SOURCE_FORM_STAGES

    rows = checked_documents(documents)
    screened_rows = []
    source_excluded = {}
    for row, record in rows:
        if quality_policy.excluded_source(record["url"]):
            source_excluded[row] = quality_policy.SOURCE_EXCLUSION_STAGE
        else:
            screened_rows.append((row, record))
    blocklist = PublisherBlocklist() if publisher_blocklist is None else publisher_blocklist
    eligible, omitted_pages, extraction_marks, evidence = screen_documents(
        screened_rows, word_salad=word_salad, publisher_blocklist=blocklist, spam_families=spam_families,
        locality_templates=locality_templates, unrouted_review=unrouted_review, document_review=document_review,
        spam_workers=spam_workers)
    omitted_pages.update(source_excluded)
    counts = Counter({stage: 0 for stage in quality_policy.STAGES})
    counts.update(fragments=0, identical_surface_cap=0, japanese_repeat_document=0, document_minimum=0,
                  publisher_blocklist=0)
    form_counts = {stage: Counter() for stage in SOURCE_FORM_STAGES.values()}
    selection_stage = dict(omitted_pages)
    for row, (reason, scope) in evidence["source_forms"].items():
        stage = SOURCE_FORM_STAGES[reason]
        selection_stage[row] = stage
        form_counts[stage][scope] += 1
    counts.update({stage: 0 for stage in form_counts})
    for option, stage in ((word_salad, "word_salad"), (word_salad, "lexical_templates"),
                          (locality_templates, "locality_templates"), (spam_families, "spam_families"),
                          (unrouted_review, "unrouted_spam"), (document_review, "spam_document")):
        if option is not None:
            counts[stage] = 0
    template_hits, family_hits = Counter(), Counter()
    for row, record in rows:
        if row in selection_stage:
            stage = selection_stage[row]
            fragments = sum(1 for _ in source_fragments(record["text"]))
            counts["fragments"] += fragments
            counts[stage] += fragments
            for reason in evidence["blocked_templates"].get(row, ()):
                template_hits[reason] += fragments
            for reason in evidence["families_by_page"].get(row, ()):
                family_hits[reason] += fragments

    candidates, surfaces = [], defaultdict(list)
    prose_records = [(row, record) for row, record in eligible.items() if row not in selection_stage]
    if prose_records:
        selector = quality_policy.load_quality_selector(models, campaign_references=campaign_references)
        for row, record in prose_records:
            for entry in selector.candidates(record, row, counts=counts):
                coord = (entry.row, entry.start, entry.end)
                reasons = [reason for reason, spans in extraction_marks.get(row, {}).items()
                           if any(entry.start < hi and lo < entry.end for lo, hi in spans)]
                if reasons:
                    counts["lexical_templates"] += 1
                    template_hits.update(reasons)
                    continue
                surfaces[entry.digest].append(coord)
                candidates.append((coord, record))

    accepted = set()
    for coords in surfaces.values():
        if len(coords) > 3:
            accepted.update(assemble._select_contexts(coords, set(), 3, assemble.SEED))
        else:
            accepted.update(coords)
    counts["identical_surface_cap"] = len(candidates) - len(accepted)
    selected = [{"id": record["id"], "start": coord[1], "end": coord[2], "text": record["text"][coord[1]:coord[2]]}
                for coord, record in candidates if coord in accepted]
    repeated_documents, below_minimum = quality_policy.document_exclusions(
        (sentence["id"], sentence["text"]) for sentence in selected)
    retained = [sentence for sentence in selected if sentence["id"] not in repeated_documents]
    counts["japanese_repeat_document"] = len(selected) - len(retained)
    selected = [sentence for sentence in retained if sentence["id"] not in below_minimum]
    counts["document_minimum"] = len(retained) - len(selected)
    if document_window:
        windowed = sample_document_windows(selected)
        counts["document_window"] = len(selected) - len(windowed)
        selected = windowed
    omitted = {k: v for k, v in counts.items() if k != "fragments"}
    if sum(omitted.values()) + len(selected) != counts["fragments"]:
        raise ValueError("Stage counts do not reconcile to the original source fragments")
    summary = {"quality_policy_sha256": quality_policy.policy_sha256(),
               "documents": len(rows), "documents_without_url": sum(not r["url"] for _, r in rows),
               "documents_after_spam": len(eligible), "documents_omitted_by_stage": dict(Counter(omitted_pages.values())),
               "documents_omitted_for_japanese_repeats": len(repeated_documents),
               "documents_below_minimum": len(below_minimum),
               "fragments": counts["fragments"], "selected": len(selected), "omitted_by_stage": omitted,
               **{stage: {"pages_by_scope": dict(scopes)} for stage, scopes in form_counts.items()},
               "publisher_blocklist": {**blocklist.receipt(), "omitted_pages_by_scope": dict(evidence["blocked_scopes"])}}
    if word_salad is not None:
        from spam_specialists import receipt
        from word_salad_filter import VERSION

        summary["word_salad"] = {"version": VERSION, "review_sha256": word_salad.review_sha256,
                                 "decision_scope": "document",
                                 "specialists": receipt(),
                                 "omitted_pages_by_reason": dict(evidence["salad_pages"]),
                                 "lexical_template_occurrences_by_reason": dict(template_hits)}
    if spam_families is not None:
        summary["spam_families"] = {**spam_families.receipt(), "occurrences_by_family": dict(family_hits),
                                    "pages": len(evidence["families_by_page"])}
    if locality_templates is not None:
        summary["locality_templates"] = {"sha256": locality_templates.receipt(),
                                         "pages": len(evidence["localities"])}
    if unrouted_review is not None:
        summary["unrouted_spam"] = {**unrouted_review.receipt(), "pages": len(evidence["unrouted_pages"])}
    if document_review is not None:
        summary["spam_document"] = {**document_review.receipt(), "pages": len(evidence["document_flags"])}
    if document_window:
        summary["document_window"] = {"seed": DOCUMENT_WINDOW_SEED, "maximum": DOCUMENT_WINDOW_SIZE}
    return selected, summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", help="UTF-8 JSONL file, or - for stdin")
    parser.add_argument("--models", type=Path, required=True, help="Directory containing the installed Ruri and Rinna models")
    parser.add_argument("--summary", type=Path, help="Write aggregate counts as a JSON file (default: stderr)")
    parser.add_argument("--word-salad-review", type=Path, help="Enable the high-recall spam screen with a local review JSON")
    parser.add_argument("--spam-family-config", type=Path, action="append", default=[],
                        help="Apply calibrated, named spam-family scorers (repeat for multiple models)")
    parser.add_argument("--spam-unrouted-config", type=Path,
                        help="Screen pages outside all named families using local scorers")
    parser.add_argument("--spam-document-config", type=Path,
                        help="Screen pages for strong evidence of stitched or rewritten text")
    parser.add_argument("--spam-locality-archive", type=Path,
                        help="Check locality pages against a local archive of captured sibling URLs")
    parser.add_argument("--spam-workers", type=int, default=1, help="Processes for local spam models")
    parser.add_argument("--document-window", action="store_true",
                        help="Draw one fixed-seed window of up to 20 eligible sentences per document")
    args = parser.parse_args()
    if args.spam_workers < 1:
        parser.error("--spam-workers must be positive")
    if args.summary is not None and args.input != "-" and args.summary.resolve() == Path(args.input).resolve():
        parser.error("The input and summary paths must be different")
    with (open(args.input, encoding="utf-8") if args.input != "-" else nullcontext(sys.stdin)) as stream:
        docs = []
        for number, line in enumerate(stream, 1):
            if line.strip():
                try:
                    docs.append(json.loads(line))
                except json.JSONDecodeError:
                    parser.error(f"Invalid JSON on line {number}")
    try:
        word_salad = None
        if args.word_salad_review is not None:
            from word_salad_filter import WordSaladFilter

            word_salad = WordSaladFilter(args.word_salad_review)
        spam_families = None
        if args.spam_family_config:
            from spam_family_review import FamilyReview, FamilyReviews

            family_reviewers = [FamilyReview.from_config(path) for path in args.spam_family_config]
            spam_families = family_reviewers[0] if len(family_reviewers) == 1 else FamilyReviews(family_reviewers)
        unrouted_review = None
        if args.spam_unrouted_config is not None:
            from spam_family_review import UnroutedReview

            unrouted_review = UnroutedReview.from_config(args.spam_unrouted_config)
        document_review = None
        if args.spam_document_config is not None:
            from spam_document_review import DocumentReview

            document_review = DocumentReview.from_config(args.spam_document_config, args.models)
        locality_archive = nullcontext()
        if args.spam_locality_archive is not None:
            from spam_regional_specialist import LocalityTemplateArchive

            locality_archive = LocalityTemplateArchive(args.spam_locality_archive)
        with locality_archive as locality_templates:
            kept, summary = select_documents(
                docs, args.models, word_salad=word_salad, spam_families=spam_families,
                locality_templates=locality_templates, unrouted_review=unrouted_review,
                document_review=document_review, spam_workers=args.spam_workers, document_window=args.document_window)
    except (ValueError, FileNotFoundError) as exc:
        parser.exit(1, f"{exc}\n")
    for item in kept:
        print(json.dumps(item, ensure_ascii=False))
    counts_json = json.dumps(summary, sort_keys=True)
    if args.summary is None:
        print(counts_json, file=sys.stderr)
    else:
        args.summary.write_text(counts_json + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
