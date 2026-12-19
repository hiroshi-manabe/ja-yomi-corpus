"""Keep a reserve of locally selected documents without requesting annotation."""
import argparse
from collections import defaultdict
from datetime import datetime
from fcntl import LOCK_EX, LOCK_NB, flock
import gzip
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from run_yomi_queue import GROUP_SIZE, live_index, load
from yomi_api_cache import json_bytes
from yomi_batch_requests import save


def available(root):
    return GROUP_SIZE * sum(not (p / "started").exists() and not (p / "published.json").exists()
                            for p in root.glob("group-*"))


def inventory(root, config):
    paths = [root]
    if config.get("prefetch_spool"):
        paths.append((root / config["prefetch_spool"]).resolve(strict=True))
    rows = []
    for directory in paths:
        for group in directory.glob("group-*"):
            batch = load(group / "numbering.json")
            if len(batch) != GROUP_SIZE:
                raise ValueError(f"Incomplete group {group}")
            rows.extend(batch)
    if sorted(r["display_number"] for r in rows) != list(range(1, len(rows) + 1)):
        raise ValueError("Non-contiguous queue")
    sentences = [n for row in rows for n in row["sentences"]]
    if (len(set(sentences)) != len(sentences) or len({int(r["source_id"]) for r in rows}) != len(rows)
            or len({r["number"] for r in rows}) != len(rows)):
        raise ValueError("Duplicate IDs in queue")
    live = live_index()
    numbers = {row["display_number"]: row["number"] for row in rows}
    if (live["annotation_queue"] != config["generation"] or any(
            numbers.get(r["display_number"]) != r["number"] for r in live["documents"])):
        raise ValueError("Live queue differs from local numbering")
    return (len(rows), max(int(r["source_id"]) for r in rows), max(r["number"] for r in rows),
            max(sentences), max(int(p.name[6:]) for p in root.glob("group-*")))


def candidates(root, after):
    import quality_policy
    diag = root.parent.parent
    from select_documents import select_documents, sample_document_windows
    from spam_document_review import DocumentReview
    from spam_family_review import FamilyReview, FamilyReviews, UnroutedReview
    from spam_regional_specialist import LocalityTemplateArchive
    from word_salad_filter import WordSaladFilter

    pin = load(diag / "sudachi-segmentation-preflight-100000/draw.json")
    audit = diag / "retained-sentence-audit-20261123"
    inputs = {}
    for name in pin["pools"]:
        with gzip.open(audit / name / "raw.json.gz", "rt") as stream:
            for row in json.load(stream)["documents"].values():
                inputs.setdefault(int(row["id"]), row)
    if len(inputs) != pin["available_documents"]:
        raise ValueError("Local source frame differs from pinned count")
    # A small refill can use the unused end of the last screened block.
    # Cache only window rows. The text is verified against the source on install.
    cache = root / "selection-tail.json"
    if cache.is_file():
        tail = load(cache)
        if (tail["pin"] == pin and tail["policy"] == quality_policy.policy_sha256()
                and tail["first"] <= after <= tail["last"]):
            for key, rows in tail["windows"]:
                if key > after:
                    yield inputs[key], rows, tail["policy"]
            after = tail["last"]
    source = [inputs[k] for k in sorted(inputs) if k > after]
    if not source:
        return
    config = diag / "blocklist-survivor-audit/selection-runtime-config"
    models, bench = diag.parent / "models", diag.parent / "benchmark-fineweb2"
    refs = {int(k): v for k, v in load(audit / "campaign-reference-texts.json").items()}
    with LocalityTemplateArchive(bench / "spam-recall-audit-20261120/reprint-archive.sqlite") as archive:
        options = dict(word_salad=WordSaladFilter(bench / "word-salad-1000/reviewed-selection.json"),
                       locality_templates=archive, campaign_references=refs, spam_workers=6,
                       spam_families=FamilyReviews(FamilyReview.from_config(config / name) for name in
                                                  ("family-config.json", "family-additional.json")),
                       unrouted_review=UnroutedReview.from_config(config / "fallback-config.json"),
                       document_review=DocumentReview.from_config(config / "document-config.json", models))
        for start in range(0, len(source), 800):
            batch = source[start:start+800]
            rows, report = select_documents(batch, models, **options)
            by_doc = defaultdict(list)
            for row in sample_document_windows(rows):
                by_doc[row["id"]].append(row)
            print(f"Screened {len(batch)}, eligible {len(by_doc)}")
            windows = [(int(doc["id"]), by_doc[doc["id"]]) for doc in batch if doc["id"] in by_doc]
            policy = report["quality_policy_sha256"]
            save(cache, json_bytes(dict(pin=pin, policy=policy, windows=windows,
                                        first=int(batch[0]["id"]), last=int(batch[-1]["id"]))))
            for key, rows in windows:
                yield inputs[key], rows, policy


def install(root, config, cursor, batch):
    display, source, number, sentence, group = cursor
    docs, text, numbering = [], [], []
    if len(batch) != GROUP_SIZE or len({policy for _, _, policy in batch}) != 1:
        raise ValueError("Incomplete group or inconsistent policy")
    for doc, rows, policy in batch:
        if not 5 <= len(rows) <= 20 or int(doc["id"]) <= source:
            raise ValueError("Invalid window or source order")
        source = int(doc["id"])
        display += 1
        number += 1
        offsets = []
        for row in rows:
            if row["id"] != doc["id"] or doc["text"][row["start"]:row["end"]] != row["text"]:
                raise ValueError("Incorrect source span")
            sentence += 1
            text.append(dict(number=sentence, text=row["text"]))
            offsets.append(dict(number=sentence, start=row["start"], end=row["end"]))
        docs.append(dict(number=number, text=doc["text"], url=doc.get("url"), sentences=offsets))
        numbering.append(dict(number=number, display_number=display, source_id=doc["id"],
                              sentences=[r["number"] for r in offsets]))
    with TemporaryDirectory(dir=root, prefix=".reserve-") as tmp:
        stage = Path(tmp) / "group"
        stage.mkdir()
        for name, value in (("documents", dict(documents=docs)), ("sentences", dict(rows=text)),
                            ("numbering", numbering), ("selection", dict(quality_policy_sha256=policy))):
            (stage / f"{name}.json").write_bytes(json_bytes(value))
        with (root / "worker.lock").open("a") as lock:
            flock(lock, LOCK_EX)
            dest = root / f"group-{group+1:03d}"
            if load(root / "queue.json") != config or dest.exists():
                raise ValueError("Queue changed while selecting")
            stage.rename(dest)
    return display, source, number, sentence, group+1


def refill(root, target):
    if available(root) >= target:
        return
    config = load(root / "queue.json")
    cursor = inventory(root, config)
    print(datetime.now().isoformat(), "Selecting after", cursor[0], "reserve", available(root))
    batch = []
    for item in candidates(root, cursor[1]):
        batch.append(item)
        if len(batch) == GROUP_SIZE:
            cursor = install(root, config, cursor, batch)
            batch.clear()
            if available(root) >= target:
                print("Selected through", cursor[0], "reserve", available(root))
                return
    print("Source frame exhausted at", cursor[0], "reserve", available(root))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--target", type=int, default=1000)
    args = parser.parse_args()
    if args.target <= 0 or args.target % GROUP_SIZE:
        parser.error("Target must be a positive multiple of the annotation group size")
    with (args.root / "selection.lock").open("a") as lock:
        try:
            flock(lock, LOCK_EX | LOCK_NB)
        except BlockingIOError:
            raise SystemExit(0)
        refill(args.root.resolve(), args.target)
