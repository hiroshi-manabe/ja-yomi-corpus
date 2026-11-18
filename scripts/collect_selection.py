"""Build an unfrozen sentence selection and optionally audit geographic substitution across the source."""

import argparse
import concurrent.futures
import hashlib
import heapq
import json
import os
import random
import sqlite3
import time
from contextlib import closing, nullcontext
from functools import lru_cache
from pathlib import Path

import fineweb_pilot
import passage_methods
import privacy_screen
import selection_manifest as manifest
import source_snapshot as source
import template_index


BODY_METHODS = ("guarded", "length35", "length50", "length80")
STRIDE = 64
SEED = 2026111917
SAMPLE_SEED = 2026111927
CAP_VERSION = "ja-yomi-document-cap-v1"
FRAME_VERSION = "japanese-row-group-frame-1"
OCCURRENCE_VERSION = "flagged-candidates-codepoint-v1"


def frame_groups(shard, seed=SEED, stride=STRIDE):
    """Choose one group uniformly per nonempty consecutive stratum in each shard."""
    if stride < 1:
        raise ValueError("Stride must be positive")
    rng = random.Random(f"{FRAME_VERSION}:{source.REVISION}:{seed}:{shard.number}")
    return [rng.randrange(start, min(start + stride, shard.groups))
            for start in range(0, shard.groups, stride)]


def _recipe(directory, seed, stride):
    settings = {"version": FRAME_VERSION, "dataset": source.DATASET, "revision": source.REVISION,
                "catalog_sha256": hashlib.sha256(source.CATALOG.read_bytes()).hexdigest(),
                "seed": seed, "stride": stride, "fragment_coordinates": OCCURRENCE_VERSION,
                "split_boundary": fineweb_pilot.BOUNDARY.pattern, "template_schema": template_index.SCHEMA,
                "unicode": template_index.unicodedata.unidata_version,
                "municipalities_sha256": hashlib.sha256(template_index.NAMES_FILE.read_bytes()).hexdigest(),
                "privacy_sha256": hashlib.sha256(Path(privacy_screen.__file__).read_bytes()).hexdigest()}
    root = Path(directory)
    root.mkdir(parents=True, exist_ok=True)
    manifest._publish(root / "frame.json", manifest.canonical(settings) + b"\n")
    return hashlib.sha256(manifest.canonical(settings)).hexdigest()


def _stage_path(root, stage, shard):
    return root / stage / f"shard-{shard.number:03d}.sqlite"


def _setup(db, identity):
    with db:
        db.execute("CREATE TABLE IF NOT EXISTS job_identity (id INTEGER PRIMARY KEY, header TEXT NOT NULL)")
        db.execute("INSERT OR IGNORE INTO job_identity VALUES (1,?)", (identity,))
        if db.execute("SELECT header FROM job_identity WHERE id=1").fetchone() != (identity,):
            raise ValueError("Shard checkpoint configuration differs")
        db.execute("""CREATE TABLE IF NOT EXISTS receipts (number INTEGER PRIMARY KEY,
                      first_row INTEGER NOT NULL, rows INTEGER NOT NULL,
                      matches INTEGER NOT NULL, seconds REAL NOT NULL)""")


def _received(db):
    return {row[0] for row in db.execute("SELECT number FROM receipts")}


def _record(db, group, matches, seconds):
    db.execute("INSERT OR IGNORE INTO receipts VALUES (?,?,?,?,?)",
               (group.number, group.first_row, group.rows, matches, seconds))
    got = db.execute("SELECT first_row,rows,matches FROM receipts WHERE number=?", (group.number,)).fetchone()
    if got != (group.first_row, group.rows, matches):
        raise ValueError("Conflicting retry of source group")


def signatures(reader, group):
    """Yield coordinates+fingerprints after transient privacy screening; exhaust all source rows."""
    visited = 0
    for row, data in reader.rows(group.number, columns=("text",), text_mask=template_index.place_candidate_mask):
        if row != group.first_row + visited:
            raise ValueError("Source row order changed")
        visited += 1
        if not data:
            continue
        text = data["text"]
        fragments = list(passage_methods.source_fragments(text))
        allowed = privacy_screen.public_fragment_mask(fragments, privacy_screen.private_spans(text))
        for i, frag in enumerate(fragments):
            if i in allowed and template_index.may_contain_place(frag.text):
                sig = template_index.template_signature(frag.text)
                if sig:
                    yield f"{row}:{frag.start}-{frag.end}", sig
    if visited != group.rows:
        raise ValueError("Source row coverage incomplete")


def target_shard(root, shard, identity, group_numbers, group_limit, read_ahead=0):
    """Commit the deduplicated wanted fingerprints and group receipt in one transaction."""
    path = _stage_path(root, "target", shard)
    path.parent.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    added = docs = received_bytes = 0
    with closing(sqlite3.connect(path, timeout=60)) as db:
        _setup(db, identity + f":target:{shard.number}")
        with db:
            db.execute("CREATE TABLE IF NOT EXISTS wanted (shape BLOB PRIMARY KEY) WITHOUT ROWID")
        old = _received(db)
        if not old.issubset(group_numbers):
            raise ValueError("Unexpected source group in target checkpoints")
        pending = [n for n in group_numbers if n not in old][:group_limit]
        if pending:
            with source.open_shard(shard, read_ahead=read_ahead) as reader:
                for n in pending:
                    group = reader.groups[n]
                    st = time.monotonic()
                    # Each group is bounded. SQLite never sees any sentence text.
                    shapes = {sig[0] for _, sig in signatures(reader, group)}
                    with db:
                        db.executemany("INSERT OR IGNORE INTO wanted VALUES (?)", ((s,) for s in shapes))
                        _record(db, group, len(shapes), time.monotonic() - st)
                    added += 1
                    docs += group.rows
                received_bytes = reader.source.bytes_received
    return {"stage": "target", "shard": shard.number, "groups_written": added, "documents": docs,
            "bytes_received": received_bytes, "seconds": round(time.monotonic() - started, 2)}


def _readonly(path):
    return sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=60)


def _verify_receipts(db, shard, stage, expected):
    records = db.execute("SELECT number,first_row,rows FROM receipts ORDER BY number")
    iterator = iter(expected)
    previous_end = shard.first_row
    docs = 0
    for number, first, count in records:
        if next(iterator, None) != number or count <= 0 or first < previous_end:
            raise ValueError(f"Invalid {stage} coverage in source shard {shard.number}")
        if stage == "witness" and first != previous_end:
            raise ValueError("Gap in exhaustive witness scan")
        previous_end = first + count
        docs += count
    if next(iterator, None) is not None or previous_end > shard.first_row + shard.rows:
        raise ValueError(f"Incomplete {stage} shard {shard.number}")
    if stage == "witness" and docs != shard.rows:
        raise ValueError(f"Incomplete corpus scan of shard {shard.number}")
    return docs


def _db_identity(db, expected):
    if db.execute("SELECT header FROM job_identity WHERE id=1").fetchone() != (expected,):
        raise ValueError("Inventory source fingerprint differs")


def _seal(root, stage, identity, catalog, seed, stride):
    """Build an atomic merged index only when every required input receipt is present."""
    import fcntl
    import tempfile
    target = root / (stage + "-index.sqlite")
    summary = root / (stage + "-complete.json")
    with (root / (stage + "-merge.lock")).open("a+b") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if target.exists() and summary.exists():
            declared = json.loads(summary.read_bytes())
            if declared["identity"] != identity:
                raise ValueError("Sealed inventory configuration mismatch")
            with closing(_readonly(target)) as merged:
                digest, keys = _hash_shapes(merged, "wanted" if stage == "target" else "confirmed")
            if (digest, keys) != (declared["shapes_sha256"], declared["shapes"]):
                raise ValueError("Sealed geographic fingerprint inventory differs from its receipt")
            return target
        source_paths = []
        total_rows = 0
        for s in catalog:
            path = _stage_path(root, stage, s)
            if not path.exists():
                raise ValueError(f"Awaiting {stage} shard {s.number}")
            with closing(_readonly(path)) as db:
                _db_identity(db, identity + f":{stage}:{s.number}")
                expected = frame_groups(s, seed, stride) if stage == "target" else range(s.groups)
                total_rows += _verify_receipts(db, s, stage, expected)
            source_paths.append(path)
        fd, name = tempfile.mkstemp(dir=root, prefix="." + stage + "-merge-")
        os.close(fd)
        temp = Path(name)
        try:
            if stage == "target":
                with closing(sqlite3.connect(temp)) as merged:
                    with merged:
                        merged.execute("CREATE TABLE wanted (shape BLOB PRIMARY KEY) WITHOUT ROWID")
                        for path in source_paths:
                            with closing(_readonly(path)) as part:
                                merged.executemany("INSERT OR IGNORE INTO wanted VALUES (?)",
                                                   part.execute("SELECT shape FROM wanted"))
                    table = "wanted"
                    digest, keys = _hash_shapes(merged, table)
            else:
                with template_index.TemplateIndex(temp, corpus_id=identity) as merged:
                    for path in source_paths:
                        merged.merge_from(path)
                    # Unconfirmed evidence is only needed until all unions have been processed.
                    digest, keys = _hash_shapes(merged.db, "confirmed")
            os.replace(temp, target)
            manifest._publish(summary, manifest.canonical({"stage": stage, "identity": identity,
                              "shards": len(catalog), "rows": total_rows,
                              "shapes": keys, "shapes_sha256": digest}) + b"\n")
        finally:
            temp.unlink(missing_ok=True)
    return target


def _hash_shapes(db, table):
    if table not in ("wanted", "confirmed"):
        raise ValueError("Unknown shape table")
    digest = hashlib.sha256()
    n = 0
    for shape, in db.execute(f"SELECT shape FROM {table} ORDER BY shape"):
        digest.update(shape)
        n += 1
    return digest.hexdigest(), n


def witness_shard(root, shard, identity, group_numbers, group_limit):
    path = _stage_path(root, "witness", shard)
    path.parent.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    added = docs = bytes_received = 0
    with closing(_readonly(root / "target-index.sqlite")) as wanted, template_index.TemplateIndex(
            path, corpus_id=identity) as index:
        _setup(index.db, identity + f":witness:{shard.number}")
        old = _received(index.db)
        pending = [n for n in group_numbers if n not in old][:group_limit]
        if pending:
            with source.open_shard(shard) as reader:
                for n in pending:
                    group = reader.groups[n]
                    st = time.monotonic()
                    hits = [(coord, sig) for coord, sig in signatures(reader, group)
                            if wanted.execute("SELECT 1 FROM wanted WHERE shape=?", (sig[0],)).fetchone()]
                    # A crash after index commit but before receipt is safe: every occurrence
                    # is keyed by its immutable coordinates and its insertion is idempotent.
                    index.ingest_signatures(hits)
                    with index.db:
                        _record(index.db, group, len(hits), time.monotonic() - st)
                    added += 1
                    docs += group.rows
                bytes_received = reader.source.bytes_received
    return {"stage": "witness", "shard": shard.number, "groups_written": added, "documents": docs,
            "bytes_received": bytes_received, "seconds": round(time.monotonic() - started, 2)}


@lru_cache(maxsize=1)
def _fluency_model(file):
    from fluency import ShapeModel
    return ShapeModel.load(file)


def _cap_spans(row, spans, limit, seed):
    """Draw without replacement after eligibility, returning original coordinate order."""
    if limit is None or len(spans) <= limit:
        return spans
    if limit < 0:
        raise ValueError("The document cap must be nonnegative")
    prefix = f"{CAP_VERSION}:{source.REVISION}:{seed}:{row}:".encode("ascii")

    def rank(span):
        start, end = span
        return hashlib.sha256(prefix + f"{start}:{end}".encode("ascii")).digest(), span

    return sorted(heapq.nsmallest(limit, spans, key=rank))


def select_shard(root, destination, shard, identity, policy_digest, method, target_numbers,
                 templates="none", group_limit=None, model_path=None, per_document=None, sample_seed=SAMPLE_SEED):
    """Select eligible spans only within the declared frame. Record other groups as outside it."""
    from compare_selection import evaluate_row
    started = time.monotonic()
    if templates == "corpus":
        index = template_index.TemplateIndex(root / "witness-index.sqlite", corpus_id=identity, read_only=True)
    elif templates == "none":
        index = nullcontext(None)
    else:
        raise ValueError("Unknown geographic filter")
    model = _fluency_model(model_path) if model_path else None
    read_groups = documents = received = 0
    targets = set(target_numbers)
    with index as idx, manifest.ShardManifest(destination, shard, policy_digest) as output:
        if method in BODY_METHODS:
            import body_length
        def choose(row, record):
            if method in BODY_METHODS:
                parts, masks = body_length.evaluate_document(record["text"], is_template=idx.is_template if idx else None)
            else:
                parts, masks = evaluate_row(record, idx, fluency_model=model)
            spans = [(parts[i].start, parts[i].end) for i in sorted(masks[method])]
            return _cap_spans(row, spans, per_document, sample_seed)

        n, sentences = output.db.execute("SELECT COUNT(*),COALESCE(SUM(selections),0) FROM groups").fetchone()
        if n < shard.groups:
            with source.open_shard(shard, read_ahead=0) as reader:
                output.mark_outside_frame(g for g in reader.groups if g.number not in targets)
                pending = [g for g in reader.groups
                           if g.number in targets and not output.has_group(g, expected="assessed")]
                for group in pending[:group_limit]:
                    if output.process_group(reader, group, choose, columns=("text",)):
                        read_groups += 1
                        documents += group.rows
                received = reader.source.bytes_received
            n, sentences = output.db.execute("SELECT COUNT(*),SUM(selections) FROM groups").fetchone()
    return {"stage": "select", "state": "candidate", "shard": shard.number, "sentences": sentences,
            "groups_written": read_groups, "documents_assessed": documents, "complete": n == shard.groups,
            "bytes_received": received, "seconds": round(time.monotonic() - started, 2)}


def _sampling_plan(seed, stride):
    # Sampling has no dependency on a geographic dictionary, template index or quality heuristics.
    return {"version": FRAME_VERSION, "dataset": source.DATASET, "revision": source.REVISION,
            "catalog_sha256": hashlib.sha256(source.CATALOG.read_bytes()).hexdigest(), "seed": seed, "stride": stride}


def _selection_recipe(root, identity, method, templates, model_path, frame, per_document=None, sample_seed=SAMPLE_SEED):
    import inspect
    from compare_selection import evaluate_row
    import prose_passages
    import strict_selection
    import kanji_pair_pilot
    algo_files = [passage_methods, prose_passages, strict_selection, kanji_pair_pilot, fineweb_pilot, privacy_screen]
    result = {"method": method, "templates": templates, "source": source.REVISION,
              "frame_recipe": frame,
              "frame_identity": identity, "requires_quality_review": True,
              "evaluate_row_sha256": hashlib.sha256(inspect.getsource(evaluate_row).encode()).hexdigest()}
    if per_document is not None:
        if per_document < 0:
            raise ValueError("The document cap must be nonnegative")
        result["document_cap"] = {"limit": per_document, "seed": sample_seed, "version": CAP_VERSION,
                                  "implementation_sha256": hashlib.sha256(inspect.getsource(_cap_spans).encode()).hexdigest()}
    if templates == "corpus":
        algo_files.append(template_index)
        result["geographic_recipe"] = json.loads((root / "frame.json").read_bytes())
        result["witness_index"] = json.loads((root / "witness-complete.json").read_bytes())
    if method in BODY_METHODS:
        import body_coherence, body_length, body_recovery, body_selection, privacy_context
        import platform, unicodedata
        algo_files.extend((body_coherence, body_length, body_recovery, body_selection, privacy_context))
        result["python"] = platform.python_version()
        result["unicode"] = unicodedata.unidata_version
    if method == "keyword_screened" or method in BODY_METHODS:
        import keyword_risk
        algo_files.append(keyword_risk)
    if model_path:
        import fluency
        algo_files.append(fluency)
        with model_path.open("rb") as model:
            result["fluency_model_sha256"] = hashlib.file_digest(model, "sha256").hexdigest()
    result["rule_files_sha256"] = {Path(m.__file__).name: hashlib.sha256(Path(m.__file__).read_bytes()).hexdigest()
                                   for m in algo_files}
    return result


def _shard_range(value, total):
    if value is None:
        return range(total)
    first, last = value.split(":")
    first = int(first) if first else 0
    last = int(last) if last else total
    if not 0 <= first < last <= total:
        raise ValueError("Invalid half-open shard range")
    return range(first, last)


def run_stage(args):
    catalog = source.shards()
    root = args.directory.resolve()
    frame = _sampling_plan(args.seed, args.stride)
    if args.stage == "select" and args.templates == "none":
        identity = hashlib.sha256(manifest.canonical(frame)).hexdigest()
    else:
        identity = _recipe(root, args.seed, args.stride)
    selected = _shard_range(args.shards, len(catalog))
    if args.stage == "witness" or (args.stage == "select" and args.templates == "corpus"):
        _seal(root, "target", identity, catalog, args.seed, args.stride)
    if args.stage == "select":
        if args.templates == "corpus":
            _seal(root, "witness", identity, catalog, args.seed, args.stride)
        destination = args.output.resolve()
        if destination == root:
            raise ValueError("Keep the selection output in its own directory")
        per_document = getattr(args, "per_document", None)
        sample_seed = getattr(args, "sample_seed", SAMPLE_SEED)
        policy = manifest.initialize(destination, _selection_recipe(root, identity, args.method,
                                                                    args.templates, args.fluency_model, frame,
                                                                    per_document, sample_seed))
        print(json.dumps({"state": "candidate", "policy_sha256": policy}), flush=True)
    with concurrent.futures.ProcessPoolExecutor(max_workers=args.workers) as workers:
        jobs = []
        for i in selected:
            s = catalog[i]
            framed = frame_groups(s, args.seed, args.stride)
            if args.stage == "target":
                job = workers.submit(target_shard, root, s, identity, framed, args.limit_per_shard)
            elif args.stage == "witness":
                job = workers.submit(witness_shard, root, s, identity, range(s.groups), args.limit_per_shard)
            else:
                job = workers.submit(select_shard, root, destination, s, identity, policy, args.method, framed,
                                     args.templates, args.limit_per_shard, args.fluency_model, per_document, sample_seed)
            jobs.append(job)
        for job in concurrent.futures.as_completed(jobs):
            print(json.dumps(job.result()), flush=True)
    if args.stage == "select":
        print(json.dumps(manifest.candidate_status(destination)), flush=True)


def status(directory):
    config = json.loads((directory / "frame.json").read_bytes())
    catalog = source.shards()
    report = {}
    for stage in ("target", "witness"):
        completed = groups = docs = 0
        for s in catalog:
            nums = (frame_groups(s, config["seed"], config["stride"]) if stage == "target" else range(s.groups))
            path = _stage_path(directory, stage, s)
            if not path.exists():
                continue
            with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
                if db.execute("SELECT 1 FROM sqlite_master WHERE name='receipts'").fetchone():
                    n, rows = db.execute("SELECT COUNT(*),COALESCE(SUM(rows),0) FROM receipts").fetchone()
                    groups += n
                    docs += rows
                    completed += int(n == len(nums))
        expected = (sum(len(frame_groups(s, config["seed"], config["stride"])) for s in catalog)
                    if stage == "target" else sum(s.groups for s in catalog))
        report[stage] = {"complete_shards": completed, "groups": groups, "expected_groups": expected, "documents": docs}
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest="stage", required=True)
    for stage in ("target", "witness", "select"):
        cmd = subs.add_parser(stage)
        cmd.add_argument("directory", type=Path)
        cmd.add_argument("--workers", type=int, default=3)
        cmd.add_argument("--shards", help="Half-open source shard range FIRST:LAST")
        cmd.add_argument("--seed", type=int, default=SEED)
        cmd.add_argument("--stride", type=int, default=STRIDE)
        cmd.add_argument("--limit-per-shard", type=int, help="Bound new groups per shard this invocation")
        if stage == "select":
            cmd.add_argument("--templates", choices=("none", "corpus"), default="none",
                             help="Use no geographic veto, or use a separately completed corpus-wide witness index")
            cmd.add_argument("--fluency-model", type=Path, help="Local fitted model for --method fluency")
            cmd.add_argument("--per-document", type=int, help="Maximum selected sentences per document (default unlimited)")
            cmd.add_argument("--sample-seed", type=int, default=SAMPLE_SEED,
                             help=f"Seed for sampling eligible spans with --per-document (default {SAMPLE_SEED})")
            cmd.add_argument("--method", choices=("strict", "consecutive", "local_ratio", "sandwich", "hybrid", "bounded", "keyword_screened", "fluency", *BODY_METHODS),
                             required=True)
            cmd.add_argument("--output", type=Path, required=True, help="Separate versioned selection directory")
    state = subs.add_parser("status")
    state.add_argument("directory", type=Path)
    args = parser.parse_args()
    if args.stage in ("target", "witness", "select"):
        limit = getattr(args, "limit_per_shard", None)
        if args.workers < 1 or args.stride < 1 or (limit is not None and limit < 1):
            parser.error("Worker, stride and group limits must be positive")
        if args.stage == "select" and (args.method == "fluency") != bool(args.fluency_model):
            parser.error("The fluency method requires --fluency-model, used only by that method")
        if args.stage == "select" and args.per_document is not None and args.per_document < 0:
            parser.error("The document cap must be nonnegative")
        run_stage(args)
    else:
        print(json.dumps(status(args.directory), indent=2))


if __name__ == "__main__":
    main()
