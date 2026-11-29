"""Advance one scheduled tick of a local corpus annotation batch."""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from fcntl import LOCK_EX, LOCK_NB, flock
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from urllib.request import urlopen

from apply_yomi_review_issue import update_public_dictionary_history, write_bundle
from build_yomi_pages import build
import yomi_api_cache
from yomi_annotation_pipeline import run
from yomi_batch_requests import BatchPending, BatchRequests, save
from yomi_lexicon import REVIEWED

LIVE = "https://hiroshi-manabe.github.io/ja-yomi-corpus-data/"
APP_FILES = ("index.html", "review.js", "review-sessions.js", "syntax.js", "style.css", ".nojekyll")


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


def run_documents(root, transport, numbering, workers):
    rows = {r["number"]: r for r in load(root / "sentences.json")["rows"]}
    documents = {d["number"]: d for d in load(root / "documents.json")["documents"]}
    completed = root / "receipts"
    completed.mkdir(mode=0o700, exist_ok=True)
    if len(numbering) != len(documents) or set(documents) != {d["number"] for d in numbering}:
        raise ValueError("Document selection differs from the batch manifest")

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
                run(source, {"documents": [documents[number]]}, output, screen_privacy=True, verbose=False)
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
    candidates = {}
    for doc in numbering:
        directory = root / "receipts" / str(doc["number"])
        for field, name in kind.items():
            data = load(directory / f"{name}.json")
            if field == "candidates":
                candidates.update({f"{doc['number']}.{key}": entry for key, entry in data["candidates"].items()})
            else:
                rows[field].extend(data["rows"])
    source = {"rows": [{"number": row["number"], "status": "excluded"} if row["status"] == "excluded"
                       else {"number": row["number"], "text": row["text"], "status": "ready_for_reading"}
                       for row in rows["reviewed"]]}
    with TemporaryDirectory(dir=root) as scratch:
        staged = Path(scratch) / "new-documents"
        build({"rows": rows["reviewed"]}, {"rows": rows["drafts"]}, source, numbering, staged,
              dictionary_candidates={"candidates": candidates, "voting": "document"})
        staged.rename(destination)
    summary = dict(documents=len(numbering), sentences=Counter(row["status"] for row in rows["reviewed"]),
                   dictionary_candidates=Counter(item["status"] for item in candidates.values()))
    save(root / "summary.json", yomi_api_cache.json_bytes(summary))
    print("Built new documents:", summary, flush=True)
    return destination


def git(repo, *args):
    return subprocess.check_output(["/usr/bin/git", "-C", str(repo), *args], text=True).strip()


def publish(root, repo, numbering, additions):
    current = repo / "docs"
    index = load(current / "index.json")
    new_index = load(additions / "index.json")
    new_documents = {item["number"]: item for item in new_index["documents"]}
    expected = {item["number"]: item["display_number"] for item in numbering}
    if new_documents.keys() != expected.keys():
        raise ValueError("The generated bundle does not cover the selected document numbers")
    existing = {item["number"]: item for item in index["documents"]}
    if expected.keys() <= existing.keys():
        if not all(existing[number]["revision"] == item["revision"] and
                   existing[number]["display_number"] == expected[number]
                   for number, item in new_documents.items()):
            raise ValueError("One or more target documents already contain other revisions")
    else:
        if expected.keys() & existing.keys() or set(expected.values()) & {e["display_number"] for e in existing.values()}:
            raise ValueError("Document numbers overlap the current Pages bundle")
        if git(repo, "status", "--porcelain"):
            raise ValueError("The Pages checkout has pending changes")
        docs = {number: load(additions / "documents" / f"{number}.json") for number in new_documents}
        index["documents"].extend({**new_documents[n], "display_number": display} for n, display in expected.items())
        update_public_dictionary_history(current, index, docs, REVIEWED)
        with TemporaryDirectory(dir=root) as scratch:
            staging = Path(scratch) / "release"
            write_bundle(current, staging, index, docs)
            for name in APP_FILES + ("index.json",):
                save(current / name, (staging / name).read_bytes())
            for number in docs:
                name = f"{number}.json"
                save(current / "documents" / name, (staging / "documents" / name).read_bytes())
        git(repo, "add", "docs")
        git(repo, "diff", "--cached", "--check")
        git(repo, "commit", "-m", f"Publish documents {min(expected.values())}–{max(expected.values())}")
    git(repo, "push")
    with urlopen(LIVE + "index.json?rev=" + git(repo, "rev-parse", "HEAD"), timeout=30) as response:
        live = {entry["number"]: entry for entry in json.load(response)["documents"]}
    if not all(n in live and live[n]["revision"] == new_documents[n]["revision"] and live[n]["display_number"] == expected[n]
               for n in expected):
        print("Waiting for GitHub Pages deployment", flush=True)
        return
    save(root / "published.json", yomi_api_cache.json_bytes({"commit": git(repo, "rev-parse", "HEAD"), "documents": list(expected.values())}))
    print("Verified the new document revisions on GitHub Pages", flush=True)


def tick(root, repo, workers):
    if (root / "published.json").exists():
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
    done = run_documents(root, transport, numbering, workers)
    print(f"{done}/{len(numbering)} documents complete. {len(transport.pending)} new requests ready.", flush=True)
    if done == len(numbering):
        publish(root, repo, numbering, build_new_documents(root, numbering))
    elif transport.pending:
        transport.submit_pending()
    else:
        raise RuntimeError("The incomplete batch produced no further requests")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="Private directory containing sentences, documents and numbering JSON")
    parser.add_argument("pages_repo", type=Path)
    parser.add_argument("--workers", type=int, default=8)
    args = parser.parse_args()
    os.umask(0o077)
    with (args.directory / "worker.lock").open("a") as lock:
        try:
            flock(lock, LOCK_EX | LOCK_NB)
        except BlockingIOError:
            return
        tick(args.directory, args.pages_repo, args.workers)


if __name__ == "__main__":
    main()
