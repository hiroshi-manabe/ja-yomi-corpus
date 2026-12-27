"""Validate queued dictionary registrations outside the Pages publication lock."""
import argparse
from copy import deepcopy
from datetime import datetime, timezone
from fcntl import LOCK_EX, LOCK_NB, flock
import os
from pathlib import Path
from shutil import copyfile, copytree
from tempfile import TemporaryDirectory

from yomi_github import run_scheduled
from apply_yomi_review_issue import (preflight_registrations, refresh_queued_registrations,
                                    register_requested, revision, store_registrations,
                                    update_public_dictionary_history, write_bundle)
from run_yomi_issue_worker import (FILES, GENERATED, PAGES_LOCK, REVIEWED, STATE, fingerprint, git,
                                   has_receipt, initialize_checkout, load, publish_pending, write_private)
from yomi_api_cache import json_bytes
from yomi_dictionary_registration import disabled_pairs, proposal_key, registration_base, registration_groups
from yomi_lexicon import annotation_dictionary


def next_job(index, state):
    ready = [item for item in index.get("dictionary_pending", ())
             if item["submission"] in state.get("dictionary_queue", {})
             and has_receipt(index, item.get("issue"), item["submission"])]
    return min(ready, key=lambda item: (item["date"], item["issue"]), default=None)


def current_checkout(directory):
    repo = initialize_checkout(directory)
    git(repo, "fetch", "--quiet", "origin", "main")
    upstream = git(repo, "rev-parse", "origin/main")
    git(repo, "merge", "--ff-only", "--quiet", upstream)
    if git(repo, "rev-parse", "HEAD") != upstream:
        raise ValueError("The Pages checkout is ahead of GitHub without a pending release")
    return repo, upstream


def issuer_documents(bundle, index, job):
    ids = {request[0] for request in job["requests"]} | {
        source["document"] for sources in job["origins"].values() for source in sources
    }
    return {entry["number"]: load(bundle / "documents" / f'{entry["number"]}.json')
            for entry in index["documents"] if entry["number"] in ids and entry["state"] != "excluded"}


def check_job(bundle, index, lexicon, job):
    """Classify explicit requests and compare new forms against the pinned dictionary."""
    docs = issuer_documents(bundle, index, job)
    dictionary = annotation_dictionary(source=lexicon)
    blocked = disabled_pairs(load(lexicon))
    eligible = {(number, row["number"]) for number, doc in docs.items() if not doc.get("skipped")
                for row in doc["sentences"] if row["status"] == "draft"}
    origins = {key: [source for source in sources if (source["document"], source["sentence"]) in eligible]
               for key, sources in deepcopy(job["origins"]).items()}
    rows = []
    for group in registration_groups(job["rows"]).values():
        base = registration_base(group)
        target = proposal_key(dict(lemma=base["surface"], reading=base["reading"]))
        if origins.get(target) and target not in blocked and not any(
                entry.reading_form() == base["reading"] for entry in dictionary.lookup(base["surface"])):
            rows.extend(group)
    receipt = dict(dictionary_entries=rows, dictionary_origins=origins)
    requests = {}
    for number, sentence, start, end, surface, reading in job["requests"]:
        doc = docs.get(number)
        if not doc or doc["state"] != "completed" or doc.get("skipped"):
            continue
        row = next((row for row in doc["sentences"] if row["number"] == sentence), None)
        # Detailed approval can leave the original boundary-review status intact.
        if row and row["status"] in {"draft", "boundary_review"} and any(
                (u["start"], u["end"], u["surface"], u["reading"]) == (start, end, surface, reading)
                for u in row.get("units", ())):
            requests[number, sentence, start, end] = surface, reading
    declines = []
    register_requested(docs, requests, dictionary, blocked, receipt, declines=declines)
    explicit_badges = {}
    for number, sentence, start, end in requests:
        row = next(row for row in docs[number]["sentences"] if row["number"] == sentence)
        explicit_badges.setdefault((number, sentence), []).extend(
            badge for badge in row.get("dictionary", ()) if badge["kind"] == "registered"
            and badge["span"] == [start, end] and not badge.get("pending_registration"))
    # Rejected forms are saved disabled for the history and manual retry.
    candidates = list(rows)
    rejected = preflight_registrations(bundle, index, {}, lexicon, receipt)
    event = dict(job["event"], date=datetime.now(timezone.utc).isoformat(timespec="seconds"))
    store_registrations(lexicon, candidates, event=event, origins=origins, rejected=rejected)
    return receipt["dictionary_entries"], rejected, declines, explicit_badges


def finalize_badges(bundle, index, job, explicit_badges, lexicon):
    submission = job["event"]["submission"]
    docs = issuer_documents(bundle, index, job)
    dictionary = annotation_dictionary(source=lexicon)
    changed = {}
    for entry in index["documents"]:
        number = entry["number"]
        if number not in docs:
            continue
        doc = docs[number]
        modified = False
        for row in doc["sentences"]:
            before = row.get("dictionary", [])
            badges = []
            for badge in before:
                if badge.get("pending_registration") != submission:
                    badges.append(badge)
                elif any(m.reading_form() == badge["reading"] for m in dictionary.lookup(badge["lemma"])):
                    badges.append({k: v for k, v in badge.items() if k != "pending_registration"})
            for badge in explicit_badges.get((number, row["number"]), ()):
                if badge not in badges and any(m.reading_form() == badge["reading"]
                                               for m in dictionary.lookup(badge["lemma"])):
                    badges.append(badge)
            if badges != before:
                modified = True
                if badges:
                    row["dictionary"] = badges
                else:
                    row.pop("dictionary", None)
        if modified:
            revision(doc)
            entry["revision"] = doc["revision"]
            changed[number] = doc
    return changed


def tick(directory, lock):
    with TemporaryDirectory(dir=directory) as temporary:
        work = Path(temporary)
        with lock.open("a") as publication:
            flock(publication, LOCK_EX)
            if (directory / "pending").exists() or not STATE.exists():
                return
            state = load(STATE)
            if not state.get("dictionary_queue"):
                return
            repo, _ = current_checkout(directory)
            index = load(repo / "docs/index.json")
            item = next_job(index, state)
            if item is None:
                return
            submission = item["submission"]
            job = state["dictionary_queue"][submission]
            lexicon = work / "reviewed.json"
            copyfile(REVIEWED, lexicon)
            before_lexicon = fingerprint(lexicon)
            snapshot = copytree(repo / "docs", work / "snapshot")
        print(f"Issue #{item['issue']}: checking queued dictionary registrations", flush=True)
        accepted, rejected, declines, explicit_badges = check_job(snapshot, index, lexicon, job)
        with lock.open("a") as publication:
            flock(publication, LOCK_EX)
            if (directory / "pending").exists() or fingerprint(REVIEWED) != before_lexicon:
                print("The dictionary or pending publication changed; retrying on the next tick", flush=True)
                return
            repo, upstream = current_checkout(directory)
            bundle = repo / "docs"
            before = {name: fingerprint(path) for name, path in FILES.items()}
            if before["reviewed.json"] != before_lexicon:
                return
            index, state = load(bundle / "index.json"), load(STATE)
            if next_job(index, state) != item or state["dictionary_queue"].get(submission) != job:
                return
            if issuer_documents(bundle, index, job) != issuer_documents(snapshot, load(snapshot / "index.json"), job):
                print("Source documents changed during validation; retrying on the next tick", flush=True)
                return
            docs = finalize_badges(bundle, index, job, explicit_badges, lexicon)
            refresh_queued_registrations(bundle, index, docs, lexicon, accepted)
            index["dictionary_pending"].remove(item)
            if declines:
                index.setdefault("dictionary_declines", []).extend(dict(decision, **item) for decision in declines)
            state["dictionary_queue"].pop(submission)
            # A recovery job can cover only the missing requests from an earlier issue.
            receipt = state["submissions"][submission]
            receipt.setdefault("dictionary_entries", []).extend(accepted)
            receipt.setdefault("dictionary_rejections", {}).update(rejected)
            receipt.setdefault("dictionary_declines", []).extend(declines)
            update_public_dictionary_history(bundle, index, docs, lexicon)
            staged = work / "release"
            write_bundle(bundle, staged / "pages", index, docs, lexicon=lexicon)
            copyfile(lexicon, staged / "reviewed.json")
            write_private(staged / "state.json", json_bytes(state))
            write_private(staged / "job.json", json_bytes(dict(kind="dictionary", number=item["issue"],
                          submission=submission, base=upstream, before=before, close=[])))
            staged.rename(directory / "pending")
            publish_pending(directory, repo, upstream)
            print(f"Issue #{item['issue']}: {len(registration_groups(accepted))} registered, "
                  f"{len(rejected)} held, {len(declines)} declined", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="Private directory of the issue worker")
    args = parser.parse_args()
    os.umask(0o077)
    directory = args.directory.resolve()
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    GENERATED.mkdir(mode=0o700, parents=True, exist_ok=True)
    PAGES_LOCK.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (directory / "dictionary-worker.lock").open("a") as lock:
        try:
            flock(lock, LOCK_EX | LOCK_NB)
        except BlockingIOError:
            return
        tick(directory, PAGES_LOCK)


if __name__ == "__main__":
    run_scheduled(main)
