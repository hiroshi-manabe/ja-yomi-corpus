"""Replenish the live bulk-review queue in whole annotation groups."""
import argparse
from fcntl import LOCK_EX, LOCK_NB, flock
import json
import os
from pathlib import Path
from urllib.request import Request, urlopen

from run_yomi_batch import LIVE, load, tick as advance_group
from yomi_lexicon import REVIEWED

GROUP_SIZE = 10
READY_TARGET = 200
MAX_IN_FLIGHT = 3


def live_index():
    request = Request(LIVE + "index.json", headers={"Cache-Control": "no-cache"})
    with urlopen(request, timeout=30) as response:
        return json.load(response)


def tick(root, repo, generation, publication_lexicon):
    index = live_index()
    active_generation = index.get("annotation_queue")
    if active_generation not in (None, generation):
        raise ValueError("Pages contains a different annotation queue")
    visible = {entry["number"]: entry for entry in index["documents"]} if active_generation == generation else {}
    ready = sum(entry["state"] == "bulk" and entry["count"] > 0 for entry in visible.values())
    queued, active = [], []
    unpublished = 0
    for group in sorted(root.glob("group-*")):
        numbering = load(group / "numbering.json")
        if len(numbering) != GROUP_SIZE:
            raise ValueError(f"{group.name} must have {GROUP_SIZE} documents")
        if all(entry["number"] in visible for entry in numbering):
            if not (group / "published.json").exists():
                active.append(group)  # Finish verifying the already deployed group.
        elif (group / "started").exists():
            active.append(group)
            unpublished += 1
        else:
            queued.append(group)
    capacity = max(0, MAX_IN_FLIGHT - unpublished)
    shortage = max(0, READY_TARGET - ready - unpublished * GROUP_SIZE)
    adding = min(capacity, (shortage + GROUP_SIZE - 1) // GROUP_SIZE)
    for group in queued[:adding]:
        (group / "started").touch()
        active.append(group)
    print(f"{ready} editable, {unpublished} unpublished groups in flight, {min(adding, len(queued))} started", flush=True)
    if shortage and not queued and not active:
        print("The selected source pool is exhausted", flush=True)
    for group in active:
        try:
            advance_group(group, repo, GROUP_SIZE, publication_lexicon=publication_lexicon,
                          sync_pages=True, generation=generation)
        except Exception as error:
            # Keep one failed group from holding up the other groups.
            print(f"{group.name}: {type(error).__name__}: {error}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--publication-lexicon", type=Path, default=REVIEWED)
    args = parser.parse_args()
    os.umask(0o077)
    root = args.directory.resolve()
    generation = load(root / "queue.json")["generation"]
    with (root / "worker.lock").open("a") as lock:
        try:
            flock(lock, LOCK_EX | LOCK_NB)
        except BlockingIOError:
            return
        tick(root, root / "checkout", generation, args.publication_lexicon)


if __name__ == "__main__":
    main()
