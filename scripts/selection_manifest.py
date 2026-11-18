"""Write, freeze and replay source-relative selections without storing sentence text."""

import argparse
import hashlib
import json
import os
import sqlite3
import tempfile
import zlib
from dataclasses import dataclass
from pathlib import Path

import source_snapshot as source


FORMAT = "ja-yomi-span-v2"


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def _publish(path, data):
    """Publish a complete immutable file. Concurrent identical writers are idempotent."""
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix="." + path.name + ".", delete=False) as tmp:
        name = Path(tmp.name)
        try:
            tmp.write(data)
            tmp.flush()
            os.fsync(tmp.fileno())
            try:
                os.link(name, path)
            except FileExistsError:
                if path.read_bytes() != data:
                    raise ValueError(f"Refusing to replace a different {path.name}")
        finally:
            name.unlink(missing_ok=True)


def initialize(directory, configuration):
    """Bind a selection directory to one reproducible recipe; return its SHA-256."""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    data = canonical(configuration)
    _publish(directory / "policy.json", data + b"\n")
    return hashlib.sha256(data).hexdigest()


def _uint(number):
    if number < 0:
        raise ValueError("Negative span integer")
    result = bytearray()
    while number >= 128:
        result.append((number & 127) | 128)
        number >>= 7
    result.append(number)
    return result


def _read_uint(payload, i):
    value = shift = 0
    while i < len(payload):
        byte = payload[i]
        i += 1
        value |= (byte & 127) << shift
        if byte < 128:
            return value, i
        shift += 7
        if shift > 63:
            break
    raise ValueError("Invalid manifest integer")


def text_digest(text):
    return hashlib.blake2b(text.encode("utf-8"), digest_size=16).digest()


@dataclass(frozen=True)
class Entry:
    row: int
    start: int
    end: int
    digest: bytes

    @classmethod
    def from_text(cls, row, start, end, document):
        """All offsets count Unicode code points; the end is exclusive."""
        if not 0 <= start < end <= len(document):
            raise ValueError("Empty or out-of-document sentence span")
        return cls(row, start, end, text_digest(document[start:end]))

    @property
    def sentence_id(self):
        return f"fw2-jpn-{source.REVISION}-{self.row}-{self.start}-{self.end}-{self.digest.hex()}"

    def recover(self, document):
        if Entry.from_text(self.row, self.start, self.end, document) != self:
            raise ValueError(f"Source text differs at {self.sentence_id}")
        return document[self.start:self.end]


def _ordered(group, entries):
    last_row, last_end = group.first_row, 0
    for entry in entries:
        if not group.first_row <= entry.row < group.first_row + group.rows:
            raise ValueError("Selection outside row group")
        if entry.row < last_row or (entry.row == last_row and entry.start < last_end):
            raise ValueError("Selection rows or spans overlap or are out of source order")
        if not 0 <= entry.start < entry.end or len(entry.digest) != 16:
            raise ValueError("Invalid selected span")
        yield entry
        last_row, last_end = entry.row, entry.end


def _encode(group, entries):
    payload = bytearray()
    last_row = group.first_row
    count = 0
    for entry in _ordered(group, entries):
        payload.extend(_uint(entry.row - last_row))
        payload.extend(_uint(entry.start))
        payload.extend(_uint(entry.end - entry.start))
        payload.extend(entry.digest)
        last_row = entry.row
        count += 1
    return bytes(payload), count


def _decode(group, payload):
    row, index = group.first_row, 0
    while index < len(payload):
        delta, index = _read_uint(payload, index)
        start, index = _read_uint(payload, index)
        length, index = _read_uint(payload, index)
        row += delta
        stop = index + 16
        if stop > len(payload):
            raise ValueError("Truncated span digest")
        yield Entry(row, start, start + length, payload[index:stop])
        index = stop


class ShardManifest:
    """Committed groups are immutable. A retry with another selection is refused."""

    def __init__(self, directory, shard, policy_digest, *, readonly=False):
        self.shard = shard
        self.path = Path(directory) / f"shard-{shard.number:03d}.sqlite"
        self.readonly = readonly
        self.header = canonical({"format": FORMAT, "revision": source.REVISION, "source_sha256": shard.sha256,
                                 "policy": policy_digest, "shard": shard.number, "first_row": shard.first_row,
                                 "rows": shard.rows, "groups": shard.groups})
        self.db = None

    def __enter__(self):
        if self.readonly:
            url = self.path.resolve().as_uri() + "?mode=ro"
            self.db = sqlite3.connect(url, timeout=30, uri=True)
        else:
            self.db = sqlite3.connect(self.path, timeout=30)
        try:
            if not self.readonly:
                with self.db:
                    self.db.execute("CREATE TABLE IF NOT EXISTS metadata (id INTEGER PRIMARY KEY, header BLOB NOT NULL)")
                    self.db.execute("""CREATE TABLE IF NOT EXISTS groups (
                        group_id INTEGER PRIMARY KEY, first_row INTEGER NOT NULL, rows INTEGER NOT NULL,
                        disposition TEXT NOT NULL CHECK(disposition IN ('assessed','outside_frame')),
                        selections INTEGER NOT NULL, digest BLOB NOT NULL, spans BLOB NOT NULL)""")
                    self.db.execute("INSERT OR IGNORE INTO metadata VALUES (1, ?)", (self.header,))
            record = self.db.execute("SELECT header FROM metadata WHERE id=1").fetchone()
            if not record or record[0] != self.header:
                raise ValueError("Checkpoint header differs from source or selection configuration")
            return self
        except BaseException:
            self.db.close()
            raise

    def __exit__(self, *_):
        self.db.close()

    def has_group(self, group, expected=None):
        found = self.db.execute("SELECT first_row,rows,disposition FROM groups WHERE group_id=?",
                                (group.number,)).fetchone()
        if found is not None and (found[:2] != (group.first_row, group.rows)
                                  or expected is not None and found[2] != expected):
            raise ValueError("Checkpoint refers to different source rows or frame membership")
        return found is not None

    def _write(self, group, disposition, count, digest, blob):
        s = self.shard
        if not (0 <= group.number < s.groups and group.rows > 0
                and s.first_row <= group.first_row < group.first_row + group.rows <= s.first_row + s.rows):
            raise ValueError("Group outside shard")
        fields = (group.first_row, group.rows, disposition, count, digest)
        self.db.execute("INSERT OR IGNORE INTO groups VALUES (?, ?, ?, ?, ?, ?, ?)",
                        (group.number, *fields, blob))
        stored = self.db.execute("SELECT first_row,rows,disposition,selections,digest FROM groups WHERE group_id=?",
                                 (group.number,)).fetchone()
        if stored != fields:
            raise ValueError("Conflicting checkpoint; use a new selection version")

    def write_group(self, group, entries, *, visited_rows):
        """Checkpoint an exhaustively assessed source group, including a group selecting zero."""
        if visited_rows != group.rows:
            raise ValueError("Incomplete source group cannot be checkpointed")
        payload, count = _encode(group, entries)
        with self.db:
            self._write(group, "assessed", count, hashlib.sha256(payload).digest(), zlib.compress(payload))
        return count

    def mark_outside_frame(self, groups):
        """Record geometry only. Source text in these groups was not assessed for eligibility."""
        digest, blob = hashlib.sha256(b"").digest(), zlib.compress(b"")
        with self.db:
            for group in groups:
                self._write(group, "outside_frame", 0, digest, blob)

    def process_group(self, reader, group, selector, *, columns=None):
        """Run selector(global_row, row_mapping) -> ordered (start, end) spans; resume completed groups."""
        if self.has_group(group, expected="assessed"):
            return False
        entries = []
        visited = 0
        for row, record in reader.rows(group.number, **({"columns": columns} if columns else {})):
            if row != group.first_row + visited:
                raise ValueError("Missing, duplicated or unordered source row")
            for start, end in selector(row, record):
                entries.append(Entry.from_text(row, start, end, record["text"]))
            visited += 1
        self.write_group(group, entries, visited_rows=visited)
        return True

    def blocks(self, *, with_disposition=False):
        """Validate every stored block's count, bounds, and content checksum."""
        for number, first, rows, disposition, count, digest, compressed in self.db.execute(
                "SELECT group_id,first_row,rows,disposition,selections,digest,spans FROM groups ORDER BY group_id"):
            group = source.Group(number, first, rows)
            payload = zlib.decompress(compressed)
            if hashlib.sha256(payload).digest() != digest:
                raise ValueError("Manifest block checksum mismatch")
            entries = list(_ordered(group, _decode(group, payload)))
            if len(entries) != count:
                raise ValueError("Manifest block count mismatch")
            if disposition not in ("outside_frame", "assessed") or (disposition == "outside_frame" and entries):
                raise ValueError("Selections in an outside-frame group or unknown group disposition")
            yield (group, entries, digest, disposition) if with_disposition else (group, entries, digest)

    def summary(self, reader=None, *, frame=None, required=()):
        remaining = set(required)
        expected_row = self.shard.first_row
        groups = selections = assessed_groups = assessed_rows = 0
        logical_hash = hashlib.sha256(self.header)
        for group, entries, digest, disposition in self.blocks(with_disposition=True):
            if remaining:
                remaining.difference_update(entries)
            assessed = disposition == "assessed"
            if frame is not None and (group.number in frame) != assessed:
                raise ValueError("Group disposition differs from the declared sampling frame")
            if assessed:
                assessed_groups += 1
                assessed_rows += group.rows
            if group.number != groups or group.first_row != expected_row or group.rows <= 0:
                raise ValueError(f"Missing or discontinuous row groups in {self.path.name}")
            if reader is not None:
                if group != reader.groups[group.number]:
                    raise ValueError("Checkpoint disagrees with source row-group geometry")
                if entries:
                    pending = iter(entries)
                    entry = next(pending)
                    for row, record in reader.rows(group.number, columns=("text",)):
                        while entry is not None and entry.row == row:
                            entry.recover(record["text"])
                            entry = next(pending, None)
                    if entry is not None:
                        raise ValueError("Source did not yield every selected row")
            logical_hash.update(canonical([group.number, group.first_row, group.rows, disposition, len(entries), digest.hex()]) + b"\n")
            groups += 1
            selections += len(entries)
            expected_row += group.rows
        if remaining:
            raise ValueError("A reviewed addition is missing from the assembled inventory")
        if groups != self.shard.groups or expected_row != self.shard.first_row + self.shard.rows:
            raise ValueError(f"Incomplete source coverage in {self.path.name}")
        return {"number": self.shard.number, "rows": self.shard.rows, "groups": groups, "sentences": selections,
                "assessed_rows": assessed_rows, "assessed_groups": assessed_groups,
                "outside_frame_groups": groups - assessed_groups, "outside_frame_rows": self.shard.rows - assessed_rows,
                "logical_sha256": logical_hash.hexdigest()}


def expected_frame(settings, shard):
    if "frame_recipe" not in settings:
        return None
    from collect_selection import frame_groups
    plan = settings["frame_recipe"]
    regular = set(frame_groups(shard, plan["seed"], plan["stride"]))
    extra = settings.get("supplemental_groups", {}).get(str(shard.number), [])
    if not all(0 <= n < shard.groups for n in extra):
        raise ValueError("Supplement group outside the source shard")
    return regular.union(extra)


def _required_additions(directory, settings):
    from bisect import bisect_right
    from collections import defaultdict
    required = defaultdict(list)
    if "supplement_sha256" in settings:
        approved = json.loads((directory / "supplements.json").read_bytes())
        if (hashlib.sha256(canonical(approved)).hexdigest() != settings["supplement_sha256"]
                or approved["revision"] != source.REVISION):
            raise ValueError("Supplement evidence differs from its policy")
        catalog = source.shards()
        ends = [s.first_row + s.rows for s in catalog]
        for item in approved["entries"]:
            entry = Entry(item["row"], item["start"], item["end"], bytes.fromhex(item["digest"]))
            if not 0 <= entry.row < ends[-1]:
                raise ValueError("Supplement row outside the source catalog")
            required[catalog[bisect_right(ends, entry.row)].number].append(entry)
    return required


def _external_counts(directory, settings, web_sentences, *, replay=False):
    digest = settings.get("external_selection_sha256")
    if digest is None:
        return {}
    import external_selection
    evidence = json.loads((directory / "external-selection.json").read_bytes())
    if hashlib.sha256(canonical(evidence)).hexdigest() != digest:
        raise ValueError("External selection differs from the approved policy")
    result = external_selection.verify(evidence, replay=replay)
    return {"external_sentences": result["sentences"], "external_sources": result["sources"],
            "total_sentences": web_sentences + result["sentences"]}


def _inventory(directory, policy_digest, replay, *, workers=1):
    from concurrent.futures import ThreadPoolExecutor
    from contextlib import nullcontext
    directory = Path(directory)
    settings = json.loads((directory / "policy.json").read_text(encoding="utf-8"))
    if hashlib.sha256(canonical(settings)).hexdigest() != policy_digest:
        raise ValueError("Selection recipe fingerprint mismatch")
    required = _required_additions(directory, settings)

    def check(shard):
        frame = expected_frame(settings, shard)
        sparse = frame is not None and len(frame) * 2 < shard.groups
        with ShardManifest(directory, shard, policy_digest, readonly=True) as m:
            if replay:
                handle = source.open_shard(shard, read_ahead=0) if sparse else source.open_shard(shard)
            else:
                handle = nullcontext(None)
            with handle as reader:
                return m.summary(reader, frame=frame, required=required[shard.number])

    if workers < 1:
        raise ValueError("Verify workers must be positive")
    if workers == 1:
        reports = [check(shard) for shard in source.shards()]
    else:
        with ThreadPoolExecutor(max_workers=workers) as pool:
            reports = list(pool.map(check, source.shards()))
    inventory = {"format": FORMAT, "dataset": source.DATASET, "config": "jpn_Jpan", "split": "train",
            "revision": source.REVISION, "policy_sha256": policy_digest,
            "source_catalog_sha256": hashlib.sha256(source.CATALOG.read_bytes()).hexdigest(),
            **{key: sum(s[key] for s in reports) for key in
               ("rows", "groups", "assessed_rows", "assessed_groups", "outside_frame_rows", "outside_frame_groups", "sentences")},
            "shards": reports}
    inventory.update(_external_counts(directory, settings, inventory["sentences"], replay=replay))
    return inventory


def candidate_status(directory):
    directory = Path(directory)
    settings = json.loads((directory / "policy.json").read_bytes())
    policy = hashlib.sha256(canonical(settings)).hexdigest()
    result = {"policy_sha256": policy, "state": "frozen" if (directory / "freeze.json").exists() else "candidate",
              "complete_shards": 0, "assessed_groups": 0, "assessed_rows": 0, "outside_frame_groups": 0,
              "outside_frame_rows": 0, "sentences": 0}
    for shard in source.shards():
        m = ShardManifest(directory, shard, policy, readonly=True)
        if not m.path.exists():
            continue
        with m:
            groups = 0
            for state, n, rows, count in m.db.execute(
                    "SELECT disposition,COUNT(*),SUM(rows),SUM(selections) FROM groups GROUP BY disposition"):
                groups += n
                result[state + "_groups"] += n
                result[state + "_rows"] += rows
                result["sentences"] += count
            result["complete_shards"] += int(groups == shard.groups)
    result.update(_external_counts(directory, settings, result["sentences"]))
    return result


def _review_binding(directory, policy_digest, report, *, inventory, publish):
    settings = json.loads((directory / "policy.json").read_bytes())
    if report is None:
        if settings.get("requires_quality_review"):
            raise ValueError("A completed retained/rejected and coverage review is required before freezing")
        return {}
    # Link the exact decision and reports to this candidate, without storing example sentences.
    if not isinstance(report, dict) or report.get("policy_sha256") != policy_digest or report.get("decision") != "accept":
        raise ValueError("Review must accept this specific selection policy")
    for field in ("retained_review", "rejected_review", "coverage_review"):
        if not report.get(field):
            raise ValueError(f"Missing quality review field {field}")
    if settings.get("requires_inventory_review"):
        actual = hashlib.sha256(canonical(inventory)).hexdigest()
        if report.get("inventory_sha256") != actual:
            raise ValueError("Quality review identifies a different occurrence inventory")
    data = canonical(report)
    if publish:
        _publish(directory / "quality-review.json", data + b"\n")
    return {"review_sha256": hashlib.sha256(data).hexdigest()}


def freeze(directory, policy_digest, *, review=None):
    """Explicitly freeze a fully accounted, reviewed, nonempty selection."""
    directory = Path(directory)
    result = _inventory(directory, policy_digest, False)
    binding = _review_binding(directory, policy_digest, review, inventory=result, publish=False)
    if not result["sentences"]:
        raise ValueError("Cannot freeze an empty corpus")
    if binding:
        _review_binding(directory, policy_digest, review, inventory=result, publish=True)
    result.update(binding)
    _publish(directory / "freeze.json", canonical(result) + b"\n")
    return result


def verify(directory, policy_digest, *, replay=False, workers=1):
    """Use replay=True to resolve every selected sentence against the original remote text."""
    directory = Path(directory)
    declared = json.loads((directory / "freeze.json").read_bytes())
    report = json.loads((directory / "quality-review.json").read_bytes()) if "review_sha256" in declared else None
    actual = _inventory(directory, policy_digest, replay, workers=workers)
    actual.update(_review_binding(directory, policy_digest, report, inventory=actual, publish=False))
    if actual != declared:
        raise ValueError("Frozen inventory verification failed")
    return declared


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest="action", required=True)
    init = subs.add_parser("init")
    init.add_argument("directory")
    init.add_argument("recipe", type=Path)
    subs.add_parser("status").add_argument("directory")
    for name in ("freeze", "verify"):
        cmd = subs.add_parser(name)
        cmd.add_argument("directory")
        cmd.add_argument("policy_digest")
        if name == "freeze":
            cmd.add_argument("--review", type=Path, help="Completed audit for this exact candidate policy")
        if name == "verify":
            cmd.add_argument("--workers", type=int, default=1)
            cmd.add_argument("--replay", action="store_true")
    args = parser.parse_args()
    if args.action == "init":
        print(initialize(args.directory, json.loads(args.recipe.read_text())))
    elif args.action == "status":
        print(json.dumps(candidate_status(args.directory), indent=2))
    else:
        result = (freeze(args.directory, args.policy_digest,
                         review=json.loads(args.review.read_bytes()) if args.review else None) if args.action == "freeze"
                  else verify(args.directory, args.policy_digest, replay=args.replay, workers=args.workers))
        print(json.dumps({k: result[k] for k in ("rows", "sentences", "policy_sha256")}))


if __name__ == "__main__":
    main()
