"""Stream the pinned FineWeb2 Japanese training shards without storing source text."""

import argparse
import bisect
import io
import json
import os
import time
from collections import OrderedDict
from dataclasses import dataclass
from itertools import accumulate
from pathlib import Path

from fineweb_pilot import POPULATION, REVISION


DATASET = "HuggingFaceFW/fineweb-2"
SUBDIR = "data/jpn_Jpan/train"
HUB = "https://huggingface.co"
DEFAULT_COLUMNS = ("id", "url", "text")
CATALOG = Path(__file__).with_name("jpn_train_shards.json")


@dataclass(frozen=True)
class Shard:
    number: int
    first_row: int
    path: str
    size: int
    rows: int
    groups: int
    footer_length: int
    sha256: str


@dataclass(frozen=True)
class Group:
    number: int
    first_row: int
    rows: int


def shards():
    """Return source files in revision-pinned global row order."""
    entries = json.loads(CATALOG.read_text(encoding="utf-8"))
    paths = [entry["path"] for entry in entries]
    if len(entries) != 175 or paths != sorted(set(paths)) or sum(s["rows"] for s in entries) != POPULATION:
        raise ValueError("Unexpected pinned Japanese source catalog")
    result = []
    offset = 0
    for number, entry in enumerate(entries):
        result.append(Shard(number, offset, **entry))
        offset += entry["rows"]
    return tuple(result)


def verify_tree(catalog):
    import requests
    url = f"{HUB}/api/datasets/{DATASET}/tree/{REVISION}/{SUBDIR}"
    actual = []
    with requests.Session() as session:
        while url:
            with session.get(url, timeout=45) as response:
                response.raise_for_status()
                for obj in response.json():
                    if obj["type"] == "file" and obj["path"].endswith(".parquet"):
                        actual.append((obj["path"], obj["size"], obj["lfs"]["oid"]))
                url = response.links.get("next", {}).get("url")
    if sorted(actual) != [(s.path, s.size, s.sha256) for s in catalog]:
        raise ValueError("Hub file paths, sizes or content identities differ from the catalog")


class VirtualParquet(io.RawIOBase):
    """Seekable HTTP reader with a bounded forward cache. Offsets are bytes."""

    def __init__(self, shard, read_ahead):
        import requests
        super().__init__()
        self.shard = shard
        self.read_ahead = read_ahead
        self.session = requests.Session()
        self.url = f"{HUB}/datasets/{DATASET}/resolve/{REVISION}/{shard.path}"
        self.position = 0
        self.cache = OrderedDict()
        self.bytes_received = 0

    def close(self):
        self.cache.clear()
        self.session.close()
        super().close()

    def readable(self):
        return True

    def seekable(self):
        return True

    def seek(self, offset, whence=os.SEEK_SET):
        if whence == os.SEEK_CUR:
            offset += self.position
        elif whence == os.SEEK_END:
            offset += self.shard.size
        elif whence != os.SEEK_SET:
            raise ValueError("Unexpected seek origin")
        if offset < 0:
            raise ValueError("Negative file position")
        self.position = offset
        return offset

    def tell(self):
        return self.position

    def fetch(self, start, stop):
        """Read [start,stop) from the immutable source. Never accept a full-file fallback."""
        import requests
        if not 0 <= start < stop <= self.shard.size:
            raise ValueError("Invalid range")
        span = f"{start}-{stop - 1}"
        expected = f"bytes {span}/{self.shard.size}"
        for retry in range(5):
            try:
                with self.session.get(self.url, params={"r": span},
                                      headers={"Range": "bytes=" + span, "Accept-Encoding": "identity"},
                                      timeout=(15, 90), stream=True) as response:
                    response.raise_for_status()
                    if response.status_code != 206 or response.headers.get("Content-Range") != expected:
                        raise OSError("Source did not return the exact requested byte range")
                    data = response.content
                    if len(data) != stop - start:
                        raise OSError("Incomplete source range")
                    self.bytes_received += len(data)
                    return data
            except (OSError, requests.RequestException):
                if retry == 4:
                    raise
                time.sleep(2 ** retry)

    def read(self, size=-1):
        if size < 0:
            raise ValueError("Unbounded remote read is disabled")
        start = self.position
        stop = min(start + size, self.shard.size)
        if stop <= start:
            return b""
        if not self.read_ahead:
            result = self.fetch(start, stop)
        else:
            # Projected Parquet columns can seek backwards within a row group.
            # Two aligned blocks avoid downloading a whole window again at each boundary.
            chunks = []
            while start < stop:
                base = start // self.read_ahead * self.read_ahead
                if base not in self.cache:
                    self.cache[base] = self.fetch(base, min(base + self.read_ahead, self.shard.size))
                    if len(self.cache) > 2:
                        self.cache.popitem(last=False)
                self.cache.move_to_end(base)
                end = min(base + self.read_ahead, stop)
                chunks.append(self.cache[base][start - base:end - base])
                start = end
            result = b"".join(chunks)
        self.position = stop
        return result


class ShardReader:
    def __init__(self, shard, read_ahead):
        self.shard = shard
        self.source = VirtualParquet(shard, read_ahead)
        self.parquet = None

    def __enter__(self):
        import pyarrow as pa
        import pyarrow.parquet as pq
        try:
            s = self.shard
            footer = self.source.fetch(s.size - s.footer_length - 8, s.size)
            if footer[-4:] != b"PAR1" or int.from_bytes(footer[-8:-4], "little") != s.footer_length:
                raise ValueError("Unexpected Parquet footer")
            meta = pq.read_metadata(pa.BufferReader(footer))
            if meta.num_rows != s.rows or meta.num_row_groups != s.groups:
                raise ValueError("Parquet metadata disagrees with pinned catalog")
            self.parquet = pq.ParquetFile(self.source, metadata=meta, pre_buffer=False)
            if not set(DEFAULT_COLUMNS).issubset(self.parquet.schema_arrow.names):
                raise ValueError("Missing required FineWeb2 columns")
            groups = []
            offset = s.first_row
            for number in range(meta.num_row_groups):
                count = meta.row_group(number).num_rows
                if count <= 0:
                    raise ValueError("Unexpected empty row group")
                groups.append(Group(number, offset, count))
                offset += count
            if offset != s.first_row + s.rows:
                raise ValueError("Row group counts do not cover source shard")
            self.groups = tuple(groups)
            self.ends = tuple(g.first_row + g.rows for g in groups)
            return self
        except BaseException:
            self.__exit__(None, None, None)
            raise

    def __exit__(self, exc_type, exc_value, traceback):
        if self.parquet is not None:
            self.parquet.close()
        self.source.close()

    def group_for_row(self, row):
        if not self.shard.first_row <= row < self.shard.first_row + self.shard.rows:
            raise ValueError("Source row outside shard")
        return self.groups[bisect.bisect_right(self.ends, row)]

    def rows(self, group_number, columns=DEFAULT_COLUMNS, *, text_mask=None):
        """Yield every row. An optional Arrow text mask yields {} for definitely ineligible rows."""
        if not 0 <= group_number < len(self.groups):
            raise IndexError("Row group outside shard")
        group = self.groups[group_number]
        offset = group.first_row
        for batch in self.parquet.iter_batches(batch_size=128, row_groups=[group.number],
                                               columns=list(columns), use_threads=False):
            if text_mask is None:
                for record in batch.to_pylist():
                    yield offset, record
                    offset += 1
            else:
                if tuple(columns) != ("text",):
                    raise ValueError("The text prefilter expects the text column alone")
                values = batch.column(0)
                flags = text_mask(values).to_pylist()
                if len(flags) != batch.num_rows or any(v is None for v in flags):
                    raise ValueError("Unexpected candidate-mask shape")
                for j, possible in enumerate(flags):
                    yield offset, {"text": values[j].as_py()} if possible else {}
                    offset += 1
        if offset != group.first_row + group.rows:
            raise ValueError("Source returned an incomplete row group")


def open_shard(shard, read_ahead=16 << 20):
    """Use read_ahead=0 for sparse verification; sequential scans coalesce adjacent columns."""
    if read_ahead < 0:
        raise ValueError("read_ahead must be nonnegative")
    return ShardReader(shard, read_ahead)


def selected_rows(offsets, columns=DEFAULT_COLUMNS):
    """Fetch only groups with a requested row, in global source order."""
    catalog = shards()
    ends = list(accumulate(s.rows for s in catalog))
    requested = sorted(set(offsets))
    by_shard = {}
    for row in requested:
        if not 0 <= row < POPULATION:
            raise ValueError("Invalid global row")
        by_shard.setdefault(bisect.bisect_right(ends, row), []).append(row)
    for number, wanted in by_shard.items():
        with open_shard(catalog[number], read_ahead=0) as reader:
            by_group = {}
            for row in wanted:
                by_group.setdefault(reader.group_for_row(row).number, set()).add(row)
            for group, lookup in by_group.items():
                for row, record in reader.rows(group, columns):
                    if row in lookup:
                        yield row, record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify-tree", action="store_true", help="Check pinned source paths, lengths and LFS identities")
    args = parser.parse_args()
    source = shards()
    if args.verify_tree:
        verify_tree(source)
    print(json.dumps({"dataset": DATASET, "revision": REVISION, "shards": len(source),
                      "rows": sum(s.rows for s in source), "row_groups": sum(s.groups for s in source),
                      "bytes": sum(s.size for s in source)}))


if __name__ == "__main__":
    main()
