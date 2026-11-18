"""Checks for immutable group checkpoints, stable Unicode spans, and genuine full coverage."""

import io
import sqlite3
import tempfile
import unittest
from collections import OrderedDict
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

import selection_manifest as sm
import source_snapshot as src


def shard():
    return src.Shard(0, 0, "test.parquet", 10_000, 3, 2, 100, "0" * 64)


class LocalReader:
    groups = [src.Group(0, 0, 2), src.Group(1, 2, 1)]
    records = ["色は青い。空は青い。", "𠮷野へ。", "短い。"]

    def rows(self, g, columns=("text",)):
        group = self.groups[g]
        for i in range(group.first_row, group.first_row + group.rows):
            yield i, {"text": self.records[i]}


class ManifestTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.policy = sm.initialize(self.root, {"version": 1, "seed": 12})
        self.shard = shard()
        self.reader = LocalReader()

    def test_stable_source_replay_and_complete_freeze(self):
        def select(i, r):
            return {0: [(0, 5), (5, 10)], 1: [(0, 4)], 2: []}[i]
        with sm.ShardManifest(self.root, self.shard, self.policy) as m:
            for g in self.reader.groups:
                self.assertTrue(m.process_group(self.reader, g, select))
                self.assertFalse(m.process_group(self.reader, g, select))
            blocks = list(m.blocks())
            self.assertEqual([e.recover(self.reader.records[e.row]) for e in blocks[0][1]],
                             ["色は青い。", "空は青い。", "𠮷野へ。"])
            e = blocks[0][1][-1]
            with self.assertRaises(ValueError):
                e.recover("吉野へ。")
            self.assertEqual(e.sentence_id, sm.Entry.from_text(1, 0, 4, "𠮷野へ。").sentence_id)
            self.assertEqual(m.summary(self.reader)["sentences"], 3)
        with patch.object(src, "shards", return_value=[self.shard]):
            self.assertEqual(sm.freeze(self.root, self.policy), sm.verify(self.root, self.policy))
        self.assertNotIn("空は青い".encode(), (self.root / "shard-000.sqlite").read_bytes())
        self.assertEqual(sm.initialize(self.root, {"seed": 12, "version": 1}), self.policy)
        with self.assertRaises(ValueError):
            sm.initialize(self.root, {"seed": 13, "version": 1})

    def test_incomplete_and_conflicting_retries_do_not_commit(self):
        g = self.reader.groups[0]
        with sm.ShardManifest(self.root, self.shard, self.policy) as m:
            with self.assertRaises(ValueError):
                m.write_group(g, [], visited_rows=1)
            self.assertFalse(m.has_group(g))
            with self.assertRaises(ValueError):
                m.write_group(g, [sm.Entry.from_text(2, 0, 1, "a")], visited_rows=2)
            with self.assertRaises(ValueError):
                m.process_group(self.reader, g, lambda i, _: [(0, 10)] if i == 0 else [(9, 15)])
            self.assertFalse(m.has_group(g))
            e = sm.Entry.from_text(0, 0, 1, "色")
            m.write_group(g, [e], visited_rows=2)
            m.write_group(g, [e], visited_rows=2)
            with self.assertRaises(ValueError):
                m.write_group(g, [], visited_rows=2)
        with patch.object(src, "shards", return_value=[self.shard]):
            with self.assertRaises(ValueError):
                sm.freeze(self.root, self.policy)
        self.assertFalse((self.root / "freeze.json").exists())
        with self.assertRaises(ValueError):
            with sm.ShardManifest(self.root, self.shard, "different"):
                pass

    def test_corruption_and_discontinuous_coverage_detected(self):
        with sm.ShardManifest(self.root, self.shard, self.policy) as m:
            g0, g1 = self.reader.groups
            m.write_group(g0, [], visited_rows=2)
            m.write_group(src.Group(1, 1, 1), [], visited_rows=1)
            with self.assertRaises(ValueError):
                m.summary()
        path = self.root / "shard-000.sqlite"
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("UPDATE groups SET digest=? WHERE group_id=0", (b"wrong",))
        with sm.ShardManifest(self.root, self.shard, self.policy, readonly=True) as m:
            with self.assertRaises(ValueError):
                list(m.blocks())


class RangeCacheTest(unittest.TestCase):
    def test_forward_and_backwards_reads_at_cache_edges(self):
        data = bytes(range(55))
        reads = []

        class Reader(src.VirtualParquet):
            def __init__(self):
                io.RawIOBase.__init__(self)
                self.shard = type("S", (), {"size": len(data)})()
                self.read_ahead = 10
                self.cache = OrderedDict()
                self.position = 0

            def fetch(self, start, stop):
                reads.append((start, stop))
                return data[start:stop]

            def close(self):
                io.RawIOBase.close(self)

        with Reader() as reader:
            for a, b in [(8, 13), (2, 5), (13, 18), (15, 35), (50, 55), (55, 55)]:
                reader.seek(a)
                self.assertEqual(reader.read(b - a), data[a:b])
        self.assertEqual(reads, [(0, 10), (10, 20), (20, 30), (30, 40), (50, 55)])

    def test_pinned_totals(self):
        sources = src.shards()
        self.assertEqual(len(sources), 175)
        self.assertEqual(sources[-1].first_row + sources[-1].rows, 400_138_563)
        self.assertEqual(sum(s.groups for s in sources), 400_154)
        self.assertEqual(sum(s.size for s in sources), 716_653_211_753)


if __name__ == "__main__":
    unittest.main()
