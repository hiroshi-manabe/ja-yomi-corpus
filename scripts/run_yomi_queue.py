"""Replenish the live bulk-review queue in whole annotation groups."""
import argparse
from fcntl import LOCK_EX, LOCK_NB, flock
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from urllib.request import Request

from yomi_github import GitHubUnavailable, run_scheduled
from run_yomi_batch import LIVE, PAGES_LOCK, REVIEW_IMPORT, git, load, pages_index, publish, publish_ready, tick as advance_group
from yomi_api_cache import json_bytes
from yomi_batch_requests import save
from yomi_lexicon import REVIEWED

GROUP_SIZE = 10
READY_TARGET = 200
MAX_IN_FLIGHT = 3


def live_index():
    return pages_index(Request(LIVE + "index.json", headers={"Cache-Control": "no-cache"}))


def prefetched_groups(spool, published):
    groups = []
    for marker in sorted(spool.glob("group-*/prefetched.json")):
        group = marker.parent
        numbering = load(group / "numbering.json")
        present = [entry["number"] in published for entry in numbering]
        if any(present):
            if not all(present) or any(published[entry["number"]]["display_number"] != entry["display_number"]
                                       for entry in numbering):
                raise ValueError(f"{group.name} overlaps existing Pages numbering")
            continue
        receipt = load(marker)
        if len(numbering) != GROUP_SIZE or receipt != {"documents": GROUP_SIZE, "bundle": "new-documents"}:
            raise ValueError(f"Invalid prefetch receipt in {group.name}")
        groups.append((group, numbering))
    return groups


def publish_prefetched(spool, repo, generation, publication_lexicon, visible):
    if not prefetched_groups(spool, visible):
        return False
    with PAGES_LOCK.open("a") as lock:
        flock(lock, LOCK_EX)
        if (REVIEW_IMPORT / "worker/pending").is_dir():
            print("Waiting for pending review issue publication", flush=True)
            return True
        git(repo, "fetch", "--quiet", "origin", "main")
        upstream = json.loads(git(repo, "show", "origin/main:docs/index.json"))
        if upstream.get("annotation_queue") != generation:
            raise ValueError("Prefetched groups require the active Pages queue")
        groups = prefetched_groups(spool, {entry["number"]: entry for entry in upstream["documents"]})
        if not groups:
            print("Waiting for prefetched documents to reach Pages", flush=True)
            return True
        with TemporaryDirectory(dir=spool) as scratch:
            stage = Path(scratch)
            additions = stage / "bundle"
            (additions / "documents").mkdir(parents=True)
            (stage / "receipts").mkdir()
            combined = {"documents": [], "dictionary_proposals": {}}
            numbering = []
            for group, entries in groups:
                bundle = group / "new-documents"
                index = load(bundle / "index.json")
                if {item["number"] for item in index["documents"]} != {item["number"] for item in entries}:
                    raise ValueError(f"Prefetched documents disagree with numbering in {group.name}")
                numbering.extend(entries)
                combined["documents"].extend(index["documents"])
                catalog = combined["dictionary_proposals"]
                for key, pos in index.get("dictionary_proposals", {}).items():
                    catalog[key] = pos if catalog.get(key, pos) == pos else None
                for entry in entries:
                    number = str(entry["number"])
                    (additions / "documents" / f"{number}.json").symlink_to((bundle / "documents" / f"{number}.json").resolve())
                    (stage / "receipts" / number).symlink_to((group / "receipts" / number).resolve())
            if len({entry["display_number"] for entry in numbering}) != len(numbering):
                raise ValueError("Duplicate display numbers among prefetched groups")
            save(additions / "index.json", json_bytes(combined))
            publish(stage, repo, numbering, additions, publication_lexicon=publication_lexicon,
                    sync_pages=True, generation=generation, preserve_annotations=True)
    return True


def tick(root, repo, generation, publication_lexicon, next_pipeline=None, *, local_only=False,
         max_in_flight=MAX_IN_FLIGHT, prefetch_spool=None, ready_target=READY_TARGET, link_repeated=False,
         prefetch_through=None):
    visible = {}
    if not local_only:
        index = live_index()
        active_generation = index.get("annotation_queue")
        if active_generation not in (None, generation):
            raise ValueError("Pages contains a different annotation queue")
        if active_generation == generation:
            visible = {entry["number"]: entry for entry in index["documents"]}
        if prefetch_spool is not None and publish_prefetched(prefetch_spool, repo, generation, publication_lexicon, visible):
            return
    ready = sum(entry["state"] == "bulk" and not entry.get("skipped") and entry["count"] > 0
                for entry in visible.values())
    reserved, queued, active = [], [], []
    unpublished = prefetched = 0
    for group in sorted(root.glob("group-*"), key=lambda path: int(path.name[6:])):
        numbering = load(group / "numbering.json")
        if len(numbering) != GROUP_SIZE:
            raise ValueError(f"{group.name} must have {GROUP_SIZE} documents")
        if local_only and (group / "prefetched.json").exists():
            prefetched += GROUP_SIZE
        elif all(entry["number"] in visible for entry in numbering):
            if not (group / "published.json").exists():
                active.append(group)  # Finish verifying the already deployed group.
        elif (group / "started").exists():
            active.append(group)
            unpublished += 1
        elif (not local_only and prefetch_through is not None
              and all(entry["display_number"] <= prefetch_through for entry in numbering)):
            reserved.append(group)
        else:
            queued.append(group)
    queued = reserved + queued
    capacity = max(0, max_in_flight - unpublished)
    shortage = max(0, ready_target - ready - unpublished * GROUP_SIZE)
    needed = max(len(reserved), (shortage + GROUP_SIZE - 1) // GROUP_SIZE)
    adding = capacity if local_only else min(capacity, needed)
    for group in queued[:adding]:
        pin = group / "pipeline-directory.txt"
        if next_pipeline is not None and not pin.exists():
            save(pin, str(next_pipeline).encode())
        if link_repeated:
            (group / "link-repeated").touch()
        (group / "started").touch()
        active.append(group)
    if local_only:
        print(f"{prefetched} prefetched, {unpublished} groups in flight, {min(adding, len(queued))} started", flush=True)
    else:
        print(f"{ready} editable, {unpublished} unpublished groups in flight, {min(adding, len(queued))} started", flush=True)
    if not local_only and shortage and not queued and not active:
        print("The selected source pool is exhausted", flush=True)
    for group in active:
        try:
            pin = group / "pipeline-directory.txt"
            if pin.exists():
                if not local_only and (group / "published.json").exists():
                    continue
                pipeline = Path(pin.read_text(encoding="utf-8"))
                command = [sys.executable, str(pipeline / "scripts/run_yomi_batch.py"), str(group.resolve()),
                           "--local-only", "--workers", str(GROUP_SIZE)]
                subprocess.run(command, cwd=pipeline, check=True)
                if not local_only and (group / "prefetched.json").exists():
                    publish_ready(group, repo, load(group / "numbering.json"), group / "new-documents",
                                  publication_lexicon=publication_lexicon, sync_pages=True, generation=generation)
            elif local_only:
                advance_group(group, None, GROUP_SIZE, local_only=True)
            else:
                advance_group(group, repo, GROUP_SIZE, publication_lexicon=publication_lexicon,
                              sync_pages=True, generation=generation)
        except GitHubUnavailable:
            raise
        except Exception as error:
            # Keep one failed group from holding up the other groups.
            print(f"{group.name}: {type(error).__name__}: {error}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--publication-lexicon", type=Path, default=REVIEWED)
    parser.add_argument("--local-only", action="store_true", help="Process staged groups without updating Pages")
    parser.add_argument("--max-in-flight", type=int, default=MAX_IN_FLIGHT)
    args = parser.parse_args()
    if args.max_in_flight < 1:
        parser.error("--max-in-flight must be positive")
    os.umask(0o077)
    root = args.directory.resolve()
    config = load(root / "queue.json")
    ready_target = config.get("ready_target", READY_TARGET)
    if type(ready_target) is not int or ready_target < 1:
        parser.error("ready_target must be a positive integer")
    prefetch_through = config.get("prefetch_through")
    if prefetch_through is not None and (type(prefetch_through) is not int or prefetch_through < 1):
        parser.error("prefetch_through must be a positive display number")
    link_repeated = config.get("link_repeated", False)
    if type(link_repeated) is not bool:
        parser.error("link_repeated must be a boolean")
    prefetch_spool = config.get("prefetch_spool")
    if prefetch_spool is not None:
        prefetch_spool = (root / prefetch_spool).resolve(strict=True)
    next_pipeline = config.get("next_pipeline")
    if next_pipeline is not None:
        next_pipeline = (root / next_pipeline).resolve(strict=True)
        if not (next_pipeline / "scripts/run_yomi_batch.py").is_file():
            parser.error("The next pipeline must contain scripts/run_yomi_batch.py")
    with (root / "worker.lock").open("a") as lock:
        try:
            flock(lock, LOCK_EX | LOCK_NB)
        except BlockingIOError:
            return
        tick(root, root / "checkout", config.get("generation") if args.local_only else config["generation"],
             args.publication_lexicon, next_pipeline, local_only=args.local_only, max_in_flight=args.max_in_flight,
             prefetch_spool=prefetch_spool, ready_target=ready_target, link_repeated=link_repeated,
             prefetch_through=prefetch_through)


if __name__ == "__main__":
    run_scheduled(main)
