"""Select Japanese sentences from a bounded local batch using the registered native rules."""
import argparse
from collections import Counter, defaultdict
from contextlib import nullcontext
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile


ROOT = Path(__file__).resolve().parents[1]
GUARD_REV = "5d67c860405d6630a9f5aa07cf94f5239a65ff80"
GUARD_HASH = "0ba57edd3cd41e23d5c22c6afd62268532e8c952ed8ded0c1aa961cca3343d81"
PRECISION_HASH = "b65df807d14dd4d41db997a87cb410fc665e5edb2c5a5a7193391e0f76e654d6"
OMISSION_HASH = "3efd9cb64be825171372023531c62a1b817fe768de1114af605a7f97295ba049"


def guarded_worker(directory):
    # The original guarded stage used an older privacy screen than the subsequent stages.
    sys.path.insert(0, str(directory))
    import body_length
    import collect_selection as collect
    import selection_manifest as manifest
    frame = collect._sampling_plan(collect.SEED, collect.STRIDE)
    identity = hashlib.sha256(manifest.canonical(frame)).hexdigest()
    config = collect._selection_recipe(directory, identity, "guarded", "none", None, frame, 3)
    if hashlib.sha256(manifest.canonical(config)).hexdigest() != GUARD_HASH:
        raise ValueError("The guarded policy requires the pinned source and Python runtime")
    result = []
    for row, text in json.load(sys.stdin):
        parts, masks = body_length.evaluate_document(text)
        spans = [(parts[i].start, parts[i].end) for i in sorted(masks["guarded"])]
        result.append([len(parts), len(spans), collect._cap_spans(row, spans, 3, collect.SAMPLE_SEED)])
    json.dump([config, result], sys.stdout)


def guarded(rows):
    archive = subprocess.check_output(["git", "archive", GUARD_REV, "scripts"], cwd=ROOT)
    with tempfile.TemporaryDirectory() as folder:
        with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
            tar.extractall(folder, filter="data")
        result = subprocess.run(
            [sys.executable, "-B", str(Path(__file__).resolve()), "--guard-worker", str(Path(folder) / "scripts")],
            input=json.dumps([(row, record["text"]) for row, record in rows]).encode(),
            check=True, stdout=subprocess.PIPE)
    return json.loads(result.stdout)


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


def select_documents(documents, models):
    """Return kept {id,start,end,text} occurrences and aggregate selection-stage counts."""
    import assemble_selection as assemble
    import line_wrap_profile
    import precision_policy
    import refine_selection
    import selection_manifest as manifest
    import tutoring_reuse

    rows = checked_documents(documents)
    counts = Counter(documents=len(rows), documents_without_url=sum(not r["url"] for _, r in rows),
                     fragments=0, guarded=0, document_cap=0, polished=0, precision=0, boundary=0,
                     locality=0, reviewed_omissions=0, identical_surface_cap=0, selected=0)
    def summary():
        fields = ("documents", "documents_without_url", "fragments", "selected")
        report = {k: counts[k] for k in fields}
        report["omitted_by_stage"] = {k: n for k, n in counts.items() if k not in fields}
        if sum(report["omitted_by_stage"].values()) + report["selected"] != report["fragments"]:
            raise ValueError("Stage counts do not reconcile to all original fragments")
        return report

    if not rows:
        return [], summary()
    base, stages = guarded(rows)
    ruri = Path(models) / "ruri-v3-30m"
    rinna = Path(models) / "rinna-gpt2-xsmall-int8"
    polished = refine_selection.recipe(base, qualify=True, model_directory=ruri, final_checks=True)
    settings = precision_policy.recipe(polished, model_directory=rinna)
    if precision_policy.fingerprint(settings) != PRECISION_HASH:
        raise ValueError("The model assets, rule files or runtime differ from the registered precision configuration")
    chooser = precision_policy.load(settings, model_directory=rinna)
    rules = tutoring_reuse.load_registry()
    evidence = json.loads((ROOT / "docs/reviewed-malformed-omissions.json").read_bytes())
    if precision_policy.fingerprint(evidence) != OMISSION_HASH:
        raise ValueError("The registered occurrence omissions differ")
    targets = assemble._reviewed_targets(evidence, PRECISION_HASH)
    seen = {}
    candidates, surfaces = [], defaultdict(list)
    for (row, record), (nparts, allowed, capped) in zip(rows, stages, strict=True):
        text = record["text"]
        counts["fragments"] += nparts
        counts["guarded"] += nparts - allowed
        counts["document_cap"] += allowed - len(capped)
        entries = [manifest.Entry.from_text(row, start, end, text) for start, end in capped]
        polished_entries = refine_selection.choose(record, entries, qualify=True, model_directory=ruri, final_checks=True) if entries else []
        counts["polished"] += len(entries) - len(polished_entries)
        precise = chooser.choose(record, polished_entries) if polished_entries else []
        counts["precision"] += len(polished_entries) - len(precise)
        boundary = line_wrap_profile.excluded_ordinals(text, enumerate(precise))
        after_boundary = [e for i, e in enumerate(precise) if i not in boundary]
        counts["boundary"] += len(precise) - len(after_boundary)
        local = tutoring_reuse.matched_spans(record, rules) if after_boundary else {}
        after_locality = [e for e in after_boundary if (e.start, e.end) not in local]
        counts["locality"] += len(after_boundary) - len(after_locality)
        remaining = assemble._omit_reviewed(after_locality, targets, seen, 0)
        counts["reviewed_omissions"] += len(after_locality) - len(remaining)
        for e in remaining:
            coord = (e.row, e.start, e.end)
            surfaces[e.digest].append(coord)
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
    counts["selected"] = len(selected)
    return selected, summary()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", help="UTF-8 JSONL file, or - for stdin")
    parser.add_argument("--models", type=Path, required=True, help="Directory containing the installed Ruri and Rinna models")
    parser.add_argument("--summary", type=Path, help="Write aggregate counts as a JSON file (default: stderr)")
    args = parser.parse_args()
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
        kept, summary = select_documents(docs, args.models)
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
    if len(sys.argv) == 3 and sys.argv[1] == "--guard-worker":
        guarded_worker(Path(sys.argv[2]))
    else:
        main()
