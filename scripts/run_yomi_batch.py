"""Advance one scheduled tick of a local corpus annotation batch."""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from fcntl import LOCK_EX, LOCK_NB, LOCK_SH, flock
from functools import cache
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from urllib.request import urlopen

from yomi_github import github, run_scheduled
from apply_yomi_review_issue import (apply_learned_boundary_defaults, apply_provisional_b_splits,
                                     latin_choice_refresh, registered_merge_refresh, revision,
                                     update_public_dictionary_history)
from bccwj_ruby import dictionary_readings
from build_yomi_pages import (build, copy_review_app, dictionary_boundary_matches, dictionary_candidate_splits,
                              known_name_notes, mark_first_dictionary_uses,
                              mark_first_kanji_counter_reviews, mark_first_rendaku_reviews, record_unconfirmed_reading_searches,
                              record_name_search_ranges, record_unverified_name_searches,
                              refresh_compatibility_symbol_readings, refresh_ruby_alignments, refresh_reading_requirements,
                              refresh_dictionary_boundary_matches, refresh_kaomoji, refresh_contextual_boundary_choices,
                              refresh_comparison_baseline,
                              refresh_document_candidate_joins, refresh_known_name_notes, refresh_provisional_b,
                              refresh_missing_kana_number_splits, refresh_review_reading_choices, restore_confirmed_reading_searches,
                              reviewed_dictionary_forms)
import yomi_api_cache
import yomi_b_candidates
import yomi_rendaku_search
from yomi_annotation_pipeline import run
from yomi_b_candidates import b_decisions, b_key
from yomi_batch_requests import BatchPending, BatchRequests, save
from yomi_boundary_memory import SEED as BOUNDARY_HISTORY_SEED, read_history as read_boundary_history, remembered_layouts
from yomi_name_readings import unverified_name_occurrences
from yomi_pages_search import build_search_index
from yomi_dictionary_reading_cues import (dictionary_reading_annotations, refresh_latin_registration_matches,
                                          refresh_published_reading_cues)
from yomi_dictionary_registration import disabled_pairs
from yomi_lexicon import REVIEWED, annotation_dictionary, ROOT
from yomi_reading_history import frequent_readings
from yomi_rendaku_overrides import refresh_overrides
from yomi_arabic_counter_review import mark_arabic_counters
from yomi_rendaku_review import load_overrides
from yomi_source_skips import mark_contact_skips, mark_kangxi_radical_skips

LIVE = "https://hiroshi-manabe.github.io/ja-yomi-corpus-data/"
REVIEW_IMPORT = ROOT / "local-data/review-import"
PAGES_LOCK = REVIEW_IMPORT / "pages.lock"


def load(path):
    return json.loads(path.read_bytes())


@contextmanager
def transport_for_tick(transport):
    previous = yomi_api_cache.batch_transport
    yomi_api_cache.batch_transport = transport
    try:
        yield
    finally:
        yomi_api_cache.batch_transport = previous


@contextmanager
def pinned_b_decisions(root):
    """Keep all API rounds and worker threads on the same dictionary until publication."""
    pin = root / "b-decisions.json"
    if not pin.exists():
        save(pin, yomi_api_cache.json_bytes({"provisional_b_decisions": b_decisions()}))
    previous = yomi_b_candidates.STATE
    yomi_b_candidates.STATE = pin
    try:
        yield
    finally:
        yomi_b_candidates.STATE = previous


def pinned_reading_defaults(root):
    """Keep numbered requests stable while other groups and reviews are published."""
    pin = root / "reading-defaults.json"
    if not pin.exists():
        defaults = {}
        if REVIEW_IMPORT.is_dir():
            with PAGES_LOCK.open("a") as lock:
                flock(lock, LOCK_SH)
                bundle = REVIEW_IMPORT / "worker" / "checkout" / "docs"
                if (bundle / "index.json").is_file():
                    defaults = frequent_readings(bundle)
        save(pin, yomi_api_cache.json_bytes(defaults))
    return load(pin)


def run_documents(root, transport, numbering, workers, *, link_repeated=False):
    rows = {r["number"]: r for r in load(root / "sentences.json")["rows"]}
    documents = {d["number"]: d for d in load(root / "documents.json")["documents"]}
    completed = root / "receipts"
    completed.mkdir(mode=0o700, exist_ok=True)
    if len(numbering) != len(documents) or set(documents) != {d["number"] for d in numbering}:
        raise ValueError("Document selection differs from the batch manifest")
    defaults = pinned_reading_defaults(root)

    def advance(entry):
        number = entry["number"]
        destination = completed / str(number)
        if destination.exists():
            return True
        transport.begin_document(number)
        source = dict(rows=[rows[n] for n in entry["sentences"]])
        with TemporaryDirectory(dir=completed) as scratch:
            output = Path(scratch) / "receipts"
            try:
                run(source, {"documents": [documents[number]]}, output, screen_privacy=True, verbose=False,
                    link_repeated=link_repeated, reading_defaults=defaults)
            except BatchPending:
                return False
            output.rename(destination)
        print(f"Completed document {entry['display_number']}", flush=True)
        return True

    with transport_for_tick(transport), ThreadPoolExecutor(max_workers=workers) as pool:
        return sum(pool.map(advance, numbering))


def build_new_documents(root, numbering):
    destination = root / "new-documents"
    if destination.exists():
        return destination
    kind = {"reviewed": "06-reading-review", "drafts": "04-reading", "candidates": "07-dictionary-candidates"}
    rows = defaultdict(list)
    candidates, decisions, repeated = {}, {}, {}
    for doc in numbering:
        directory = root / "receipts" / str(doc["number"])
        for field, name in kind.items():
            data = load(directory / f"{name}.json")
            if field == "candidates":
                candidates.update({f"{doc['number']}.{key}": entry for key, entry in data["candidates"].items()})
            else:
                rows[field].extend(data["rows"])
                if field == "drafts":
                    rows["name_readings"].extend(data.get("name_readings", ()))
                else:
                    decisions.update(data.get("reading_review", {}).get("decisions", {}))
                    repeated.update(data.get("repeated_expressions", {}))
                    rows["repeated_search_evidence"].extend(data.get("repeated_search_evidence", ()))
    source = {"rows": [{"number": row["number"], "status": "excluded"} if row["status"] == "excluded"
                       else {"number": row["number"], "text": row["text"], "status": "ready_for_reading"}
                       for row in rows["reviewed"]]}
    with TemporaryDirectory(dir=root) as scratch:
        staged = Path(scratch) / "new-documents"
        build({"rows": rows["reviewed"], "reading_review": {"decisions": decisions},
               "repeated_expressions": repeated, "repeated_search_evidence": rows["repeated_search_evidence"]},
              {"rows": rows["drafts"], "name_readings": rows["name_readings"]},
              source, numbering, staged,
              dictionary_candidates={"candidates": candidates, "voting": "document"})
        staged.rename(destination)
    summary = dict(documents=len(numbering), sentences=Counter(row["status"] for row in rows["reviewed"]),
                   dictionary_candidates=Counter(item["status"] for item in candidates.values()))
    save(root / "summary.json", yomi_api_cache.json_bytes(summary))
    print("Built new documents:", summary, flush=True)
    return destination


def pages_index(request):
    def read():
        with urlopen(request, timeout=30) as response:
            return json.load(response)

    return github("Pages index", read)


def git(repo, *args):
    command = ["/usr/bin/git", "-C", str(repo), *args]
    if args[0] in ("fetch", "push"):
        return github(f"git {args[0]}", lambda: subprocess.check_output(
            command, text=True, timeout=120, stderr=subprocess.PIPE).strip())
    return subprocess.check_output(command, text=True, timeout=120).strip()


def pending_provisional_b(bundle, index):
    """Reserve first uses already awaiting review before appending prefetched groups."""
    return {b_key(unit["surface"], unit["reading"])
            for entry in index["documents"] if entry["state"] == "bulk" and not entry.get("skipped")
            for row in load(bundle / "documents" / f'{entry["number"]}.json')["sentences"]
            for unit in row.get("units", ())
            if any(s.get("kind") == "provisional_b" for s in unit.get("split_suggestions", ()))}


ENABLE_RENDAKU_SEARCH = False


def verify_first_rendaku(directory, docs, entries):
    """Only published first occurrences are known here, after merging prefetched groups."""
    targets = [(doc, *item) for doc in docs.values() for item in yomi_rendaku_search.targets(doc)]
    if not targets:
        return True
    transport = BatchRequests(directory)
    if transport.collect():
        return False
    cache = yomi_api_cache.APIQueryCache()
    changed = set()
    with transport_for_tick(transport):
        for doc, row, unit, payload in targets:
            try:
                response = yomi_rendaku_search.search(payload, cache)
            except BatchPending:
                continue
            except RuntimeError as error:
                # An exhausted optional lookup leaves the human check in place.
                print(f"Rendaku search for sentence {row['number']}: {error}", flush=True)
                continue
            if yomi_rendaku_search.apply_result(row, unit, response):
                changed.add(doc["number"])
    if transport.pending:
        transport.submit_pending()
        return False
    for number in changed:
        revision(docs[number])
        entries[number]["revision"] = docs[number]["revision"]
    return True


def publish(root, repo, numbering, additions, *, publication_lexicon=REVIEWED, sync_pages=False, generation=None,
            preserve_annotations=False):
    attempted = root / "publish-commit.txt"
    previous_release = False
    if sync_pages:
        git(repo, "fetch", "--quiet", "origin", "main")
        # The dedicated checkout can be rebuilt after an interrupted copy or push.
        git(repo, "reset", "--hard", "origin/main")
        git(repo, "clean", "-fd", "--", "docs")
    if attempted.exists():
        ancestor = subprocess.run(["/usr/bin/git", "-C", str(repo), "merge-base", "--is-ancestor",
                                   attempted.read_text().strip(), "HEAD"], check=False, timeout=120)
        if ancestor.returncode not in (0, 1):
            ancestor.check_returncode()
        previous_release = ancestor.returncode == 0
    current = repo / "docs"
    index = load(current / "index.json")
    new_index = load(additions / "index.json")
    new_documents = {item["number"]: item for item in new_index["documents"]}
    if generation is not None:
        active_generation = index.get("annotation_queue")
        if active_generation is None:
            if any(entry["number"] in new_documents for entry in index["documents"]):
                raise ValueError("Replacement queue must use fresh internal document IDs")
            ledger = REVIEW_IMPORT / "state.json"
            if ledger.exists() and load(ledger).get("exclusions"):
                raise ValueError("Map previous review exclusions before switching the queue")
            index.pop("arabic_counter_reviews", None)
            index.update(documents=[], annotation_queue=generation)
            index.pop("dictionary_proposals", None)
            index.pop("unconfirmed_reading_searches", None)
            index.pop("unverified_name_searches", None)
            index.pop("name_search_ranges", None)
            index.pop("reading_frequencies", None)
            index["dictionary_first_uses"] = {key: True for key, status in
                                              index.get("dictionary_first_uses", {}).items() if status is True}
        elif active_generation != generation:
            raise ValueError("Pages contains a different annotation queue")
    expected = {item["number"]: item["display_number"] for item in numbering}
    if new_documents.keys() != expected.keys():
        raise ValueError("The generated bundle does not cover the selected document numbers")
    existing = {item["number"]: item for item in index["documents"]}
    if expected.keys() <= existing.keys():
        if not all(existing[number]["display_number"] == expected[number] and
                   (previous_release or existing[number]["revision"] == item["revision"])
                   for number, item in new_documents.items()):
            raise ValueError("One or more target documents already contain other revisions")
    else:
        if expected.keys() & existing.keys() or set(expected.values()) & {e["display_number"] for e in existing.values()}:
            raise ValueError("Document numbers overlap the current Pages bundle")
        if git(repo, "status", "--porcelain"):
            raise ValueError("The Pages checkout has pending changes")
        docs = {number: load(additions / "documents" / f"{number}.json") for number in new_documents}
        ruby_refreshed = refresh_ruby_alignments(docs.values())
        seen = set(index.get("rendaku_review_seen", ()))
        kanji_seen = index.setdefault("kanji_counter_review_seen", {})
        first_uses = index.setdefault("dictionary_first_uses", {})
        provisional_seen = pending_provisional_b(current, index)
        decisions = b_decisions()
        lexicon = load(publication_lexicon)
        dictionary = annotation_dictionary(source=publication_lexicon)
        refresh_dictionary_readings = dictionary_reading_annotations(dictionary, blocked=disabled_pairs(lexicon))
        from yomi_rendaku_review import counter_lookup
        is_counter = counter_lookup(dictionary)
        lookup = cache(lambda surface: dictionary_readings(surface, dictionary))
        tokenizer = dictionary.create()
        refresh_candidate_splits = dictionary_candidate_splits(dictionary, lookup)
        forms = reviewed_dictionary_forms(lexicon)
        refresh_registered_merges = registered_merge_refresh(dictionary, forms)
        overrides = load_overrides()
        learned = remembered_layouts(read_boundary_history()) if BOUNDARY_HISTORY_SEED.is_file() else {}
        refresh_latin = latin_choice_refresh(index.get("reading_frequencies", {}), lookup)
        unconfirmed, unverified = {}, {}
        for number in sorted(docs, key=expected.__getitem__):
            receipts = root / "receipts" / str(number)
            reviewed = load(receipts / "06-reading-review.json")
            doc = docs[number]
            if doc.get("skipped"):
                new_documents[number]["skipped"] = True
            source_skips = mark_kangxi_radical_skips(doc) + mark_contact_skips(doc)
            symbol_readings = refresh_compatibility_symbol_readings(doc)
            repaired = refresh_reading_requirements(doc) or number in ruby_refreshed
            if not preserve_annotations:
                repaired |= refresh_kaomoji(doc)
            marked = mark_first_rendaku_reviews(doc, reviewed, seen)
            provisional_changed = apply_provisional_b_splits(doc, decisions, dictionary, lookup)
            registered_merges = refresh_registered_merges(doc)
            dictionary_marked = mark_first_dictionary_uses(doc, forms, first_uses)
            matches = dictionary_boundary_matches(load(receipts / "07-dictionary-candidates.json"))
            boundary_marked = refresh_dictionary_boundary_matches(doc, matches)
            boundary_marked |= refresh_latin_registration_matches(doc, dictionary.lookup)
            search_notes = restore_confirmed_reading_searches(doc, reviewed)
            drafts = load(receipts / "04-reading.json")
            names_marked = refresh_known_name_notes(doc, known_name_notes(drafts))
            human_rendaku = refresh_overrides(doc, overrides, dictionary, lookup)
            counter_marked = mark_first_kanji_counter_reviews(doc, kanji_seen, reviewed)
            counter_marked |= mark_arabic_counters(doc, index.setdefault("arabic_counter_reviews", {}), reviewed)
            record_name_search_ranges(doc, drafts, index.setdefault("name_search_ranges", {}))
            record_unverified_name_searches(doc, unverified_name_occurrences(drafts), unverified)
            provisional_changed |= refresh_provisional_b(doc, provisional_seen, decisions)
            reading_badges = refresh_dictionary_readings(doc)
            candidate_joins = refresh_document_candidate_joins(doc)
            candidate_splits = refresh_candidate_splits(doc)
            missing_splits = refresh_missing_kana_number_splits(doc)
            reading_choices = refresh_review_reading_choices(doc, lookup)
            boundary_defaults = apply_learned_boundary_defaults(doc, learned, dictionary, lookup)
            contextual_choices = refresh_contextual_boundary_choices(doc, lookup, is_counter)
            comparison_changes = refresh_comparison_baseline(doc, tokenizer, lookup, index.get("name_search_ranges"))
            reading_choices |= refresh_latin(doc)
            record_unconfirmed_reading_searches(doc, reviewed, unconfirmed)
            if (source_skips or symbol_readings or repaired or marked or registered_merges or dictionary_marked or boundary_marked
                    or human_rendaku or counter_marked or provisional_changed
                    or reading_badges or candidate_joins or candidate_splits or missing_splits or reading_choices
                    or names_marked or search_notes or boundary_defaults or contextual_choices or comparison_changes):
                revision(doc)
                new_documents[number]["revision"] = doc["revision"]
        # The combined prefetch staging directory is temporary across worker ticks.
        jobs = (root.parent if preserve_annotations else root) / "rendaku-search-jobs"
        if ENABLE_RENDAKU_SEARCH and not verify_first_rendaku(jobs, docs, new_documents):
            return
        index["rendaku_review_seen"] = sorted(seen)
        if unconfirmed:
            index.setdefault("unconfirmed_reading_searches", {}).update(unconfirmed)
        if unverified:
            index.setdefault("unverified_name_searches", {}).update(unverified)
        index["documents"].extend({**new_documents[n], "display_number": display} for n, display in expected.items())
        index["documents"].sort(key=lambda entry: entry["display_number"])
        if catalog := new_index.get("dictionary_proposals"):
            existing_proposals = index.setdefault("dictionary_proposals", {})
            for key, pos in catalog.items():
                existing_proposals[key] = pos if existing_proposals.get(key, pos) == pos else None
        update_public_dictionary_history(current, index, docs, publication_lexicon)
        copy_review_app(current)
        (current / "documents").mkdir(exist_ok=True)
        for number in docs:
            name = f"documents/{number}.json"
            save(current / name, yomi_api_cache.json_bytes(docs[number]))
        refresh_published_reading_cues(current, index, dictionary)
        build_search_index(current, index)
        save(current / "index.json", yomi_api_cache.json_bytes(index))
        git(repo, "add", "--", "docs")
        git(repo, "diff", "--cached", "--check")
        git(repo, "commit", "-m", f"Publish documents {min(expected.values())}–{max(expected.values())}")
        save(attempted, git(repo, "rev-parse", "HEAD").encode())
    git(repo, "push")
    published = pages_index(LIVE + "index.json?rev=" + git(repo, "rev-parse", "HEAD"))
    live = {entry["number"]: entry for entry in published["documents"]}
    if (generation is not None and published.get("annotation_queue") != generation) or not all(
               n in live and live[n]["display_number"] == expected[n] and
               live[n]["revision"] in {new_documents[n]["revision"], existing.get(n, {}).get("revision")}
               for n in expected):
        print("Waiting for GitHub Pages deployment", flush=True)
        return
    save(root / "published.json", yomi_api_cache.json_bytes({"commit": git(repo, "rev-parse", "HEAD"), "documents": list(expected.values())}))
    print("Verified the new document revisions on GitHub Pages", flush=True)


def publish_ready(root, repo, numbering, additions, *, publication_lexicon=REVIEWED, sync_pages=False, generation=None):
    PAGES_LOCK.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with PAGES_LOCK.open("a") as lock:
        flock(lock, LOCK_EX)
        if (REVIEW_IMPORT / "worker/pending").is_dir():
            print("Waiting for pending review issue publication", flush=True)
            return
        publish(root, repo, numbering, additions, publication_lexicon=publication_lexicon, sync_pages=sync_pages,
                generation=generation)


def tick(root, repo, workers, *, publication_lexicon=REVIEWED, sync_pages=False, generation=None, local_only=False):
    marker = root / ("prefetched.json" if local_only else "published.json")
    if marker.exists():
        return
    numbering = load(root / "numbering.json")
    source_hash = sha256(REVIEWED.read_bytes()).hexdigest()
    pin = root / "dictionary-version.txt"
    if not pin.exists():
        save(pin, source_hash.encode())
    if pin.read_text() != source_hash:
        raise ValueError("The dictionary changed during this batch")
    transport = BatchRequests(root / "jobs")
    if transport.collect():
        return
    with pinned_b_decisions(root):
        done = run_documents(root, transport, numbering, workers, link_repeated=(root / "link-repeated").exists())
        if done == len(numbering):
            additions = build_new_documents(root, numbering)
    print(f"{done}/{len(numbering)} documents complete. {len(transport.pending)} new requests ready.", flush=True)
    if done == len(numbering):
        if local_only:
            save(marker, yomi_api_cache.json_bytes({"documents": len(numbering), "bundle": additions.name}))
            return
        publish_ready(root, repo, numbering, additions, publication_lexicon=publication_lexicon,
                      sync_pages=sync_pages, generation=generation)
    elif transport.pending:
        transport.submit_pending()
    else:
        raise RuntimeError("The incomplete batch produced no further requests")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="Private directory containing sentences, documents and numbering JSON")
    parser.add_argument("pages_repo", type=Path, nargs="?")
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--publication-lexicon", type=Path, default=REVIEWED)
    parser.add_argument("--sync-pages", action="store_true", help="Rebuild the batch's dedicated checkout from origin/main")
    parser.add_argument("--generation", help="Rolling queue generation for groups that share its Pages checkout")
    parser.add_argument("--local-only", action="store_true", help="Build the review bundle without publishing to Pages")
    args = parser.parse_args()
    if args.local_only and (args.pages_repo is not None or args.sync_pages or args.generation):
        parser.error("--local-only cannot be combined with Pages arguments")
    if not args.local_only and args.pages_repo is None:
        parser.error("pages_repo is required unless --local-only is used")
    checkout_root = args.directory.parent if args.generation else args.directory
    if args.sync_pages and args.pages_repo.resolve() != (checkout_root / "checkout").resolve():
        parser.error("--sync-pages requires the batch directory's dedicated checkout")
    os.umask(0o077)
    with (args.directory / "worker.lock").open("a") as lock:
        try:
            flock(lock, LOCK_EX | LOCK_NB)
        except BlockingIOError:
            return
        tick(args.directory, args.pages_repo, args.workers, publication_lexicon=args.publication_lexicon,
             sync_pages=args.sync_pages, generation=args.generation, local_only=args.local_only)


if __name__ == "__main__":
    run_scheduled(main)
