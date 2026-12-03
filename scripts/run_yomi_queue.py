"""Replenish the live bulk-review queue in whole annotation groups."""
import argparse
from fcntl import LOCK_EX, LOCK_NB, flock
import json
import os
from pathlib import Path
import subprocess
import sys
from urllib.request import Request, urlopen

from run_yomi_batch import LIVE, load, tick as advance_group
from yomi_batch_requests import save
from yomi_lexicon import REVIEWED

GROUP_SIZE = 10
READY_TARGET = 200
MAX_IN_FLIGHT = 3


def live_index():
    request = Request(LIVE + "index.json", headers={"Cache-Control": "no-cache"})
    with urlopen(request, timeout=30) as response:
        return json.load(response)


def tick(root, repo, generation, publication_lexicon, next_pipeline=None, *, local_only=False,
         max_in_flight=MAX_IN_FLIGHT):
    visible = {}
    if not local_only:
        index = live_index()
        active_generation = index.get("annotation_queue")
        if active_generation not in (None, generation):
            raise ValueError("Pages contains a different annotation queue")
        if active_generation == generation:
            visible = {entry["number"]: entry for entry in index["documents"]}
    ready = sum(entry["state"] == "bulk" and entry["count"] > 0 for entry in visible.values())
    queued, active = [], []
    unpublished = prefetched = 0
    for group in sorted(root.glob("group-*")):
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
        else:
            queued.append(group)
    capacity = max(0, max_in_flight - unpublished)
    shortage = max(0, READY_TARGET - ready - unpublished * GROUP_SIZE)
    adding = capacity if local_only else min(capacity, (shortage + GROUP_SIZE - 1) // GROUP_SIZE)
    for group in queued[:adding]:
        pin = group / "pipeline-directory.txt"
        if next_pipeline is not None and not pin.exists():
            save(pin, str(next_pipeline).encode())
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
                pipeline = Path(pin.read_text(encoding="utf-8"))
                mode_args = ["--local-only"] if local_only else [str(repo.resolve()), "--sync-pages", "--generation",
                                                                 generation, "--publication-lexicon",
                                                                 str(publication_lexicon.resolve())]
                subprocess.run([sys.executable, str(pipeline / "scripts/run_yomi_batch.py"), str(group.resolve()),
                                "--workers", str(GROUP_SIZE), *mode_args],
                               cwd=pipeline, check=True)
            elif local_only:
                advance_group(group, None, GROUP_SIZE, local_only=True)
            else:
                advance_group(group, repo, GROUP_SIZE, publication_lexicon=publication_lexicon,
                              sync_pages=True, generation=generation)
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
             args.publication_lexicon, next_pipeline, local_only=args.local_only, max_in_flight=args.max_in_flight)


if __name__ == "__main__":
    main()
