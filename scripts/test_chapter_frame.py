import sqlite3
import tempfile
import unittest
from contextlib import closing, nullcontext
from pathlib import Path
from unittest.mock import Mock

import chapter_frame
import selection_manifest as manifest
import source_snapshot as source


class ChapterFrameTest(unittest.TestCase):
    def test_expanded_reader_patterns_and_unchanged_historical_counts(self):
        episode = 'https://kakuyomu.jp/works/123/episodes/456?ref=test'
        work = 'https://slib.net/123'
        self.assertEqual(chapter_frame.production_chapter_kind(episode),'kakuyomu-episode')
        self.assertEqual(chapter_frame.production_chapter_kind(work),'hoshizora-work')
        self.assertIsNone(chapter_frame.fiction.chapter_kind(episode))
        self.assertIsNone(chapter_frame.fiction.chapter_kind(work))
        for url in ('https://kakuyomu.jp/works/123','https://kakuyomu.jp/works/123/reviews/456',
                    'https://kakuyomu.jp/users/author','https://kakuyomu.jp/works/１２３/episodes/456',
                    'https://slib.net/123.epub','https://slib.net/a/123','https://slib.net.example/123'):
            self.assertIsNone(chapter_frame.production_chapter_kind(url))

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.directory = Path(temp.name)
        self.shard = source.Shard(2, 100, "fixture.parquet", 4000, 8, 4, 32, "2" * 64)
        self.groups = [source.Group(n, 100 + 2 * n, 2) for n in range(4)]
        self.urls = (
            "https://novel18.syosetu.com/n1234ab/1/",
            "https://novel18.syosetu.com/n5432ba/3/",
            "https://example.org/read",
            "https://www.aozora.gr.jp/cards/000001/card111.html",
            "https://www.aozora.gr.jp/cards/000001/files/333_444.html",
            "https://example.org/write",
            "https://novel18.syosetu.com/n2222ab/1/",
            "https://example.org/extra",
        )
        self.reads = []
        self.policy = manifest.initialize(self.directory, {"fixture": "chapter-selection"})
        document = "空は青い。海も青い。"

        def span(row, start=0, end=5):
            return manifest.Entry.from_text(row, start, end, document)

        with manifest.ShardManifest(self.directory, self.shard, self.policy) as selection:
            selection.write_group(self.groups[0], [span(100), span(100, 5, 10)], visited_rows=2)
            selection.write_group(self.groups[1], [span(102)], visited_rows=2)
            selection.write_group(self.groups[2], [span(104), span(105)], visited_rows=2)
            selection.mark_outside_frame([self.groups[3]])

    def opener(self, shard, **kwargs):
        self.assertEqual(shard, self.shard)
        return nullcontext(self)

    def rows(self, number, columns):
        self.assertEqual(tuple(columns), ("url",))
        self.reads.append(number)
        group = self.groups[number]
        for row in range(group.first_row, group.first_row + group.rows):
            yield row, {"url": self.urls[row - self.shard.first_row]}

    def baseline(self):
        return chapter_frame.baseline_shard(self.shard, [0, 1, 2], opener=self.opener)

    def replay(self, baseline):
        return chapter_frame.replay_shard(self.shard, baseline, self.directory, self.policy, opener=self.opener)

    def test_url_only_baseline_and_actual_selected_occurrences(self):
        base = self.baseline()
        expected_raw = {"novel18": 2, "aozora": 1}
        self.assertEqual(base, {"groups_scanned": 3, "documents": 6, "hit_groups": [0, 2],
                                "raw_documents": expected_raw})
        self.assertEqual(self.reads, [0, 1, 2])
        self.reads.clear()
        result = self.replay(base)
        self.assertEqual(result, {"groups_reopened": 2, "raw_documents": expected_raw,
                                  "retained_documents": {"novel18": 1, "aozora": 1},
                                  "retained_sentences": {"novel18": 2, "aozora": 1}})
        self.assertEqual(self.reads, [0, 2])

    def test_replay_rejects_changed_raw_count(self):
        base = self.baseline()
        base["raw_documents"] = {"novel18": 1, "aozora": 1}
        with self.assertRaises(ValueError):
            self.replay(base)

    def test_replay_rejects_changed_group_geometry(self):
        base = self.baseline()
        db_path = self.directory / "shard-002.sqlite"
        with closing(sqlite3.connect(db_path)) as db, db:
            db.execute("UPDATE groups SET rows=3 WHERE group_id=0")
        with self.assertRaises(ValueError):
            self.replay(base)

    def test_empty_group_contributes_no_selected_pages(self):
        base = chapter_frame.baseline_shard(self.shard, [1], opener=self.opener)
        self.reads.clear()
        result = self.replay(base)
        self.assertEqual(self.reads, [])
        self.assertEqual(result, {"groups_reopened": 0, "raw_documents": {},
                                  "retained_documents": {}, "retained_sentences": {}})

    def test_truncated_and_misordered_url_rows_cannot_form_a_baseline(self):
        for row_numbers in ((100,), (101, 100)):
            with self.subTest(sequence=row_numbers):
                self.rows = lambda number, columns: ((r, {"url": self.urls[0]}) for r in row_numbers)
                with self.assertRaises(ValueError):
                    chapter_frame.baseline_shard(self.shard, [0], opener=self.opener)

    def test_checkpoint_reuses_success_but_rejects_damage_and_changed_inputs(self):
        path = self.directory / "checkpoint.json"
        identity = {"plan": "frame-1", "shard": self.shard.number}
        with self.assertRaises(OSError):
            chapter_frame._checkpoint(path, identity, Mock(side_effect=OSError("test interruption")))
        self.assertFalse(path.exists())
        compute = Mock(return_value=self.baseline())
        expected = chapter_frame._checkpoint(path, identity, compute)
        self.assertEqual(chapter_frame._checkpoint(path, identity, compute), expected)
        compute.assert_called_once()
        with self.assertRaises(ValueError):
            chapter_frame._checkpoint(path, {"plan": "frame-2", "shard": self.shard.number}, compute)
        path.write_bytes(path.read_bytes().replace(b'"documents":6', b'"documents":5'))
        with self.assertRaises(ValueError):
            chapter_frame._checkpoint(path, identity, compute)
        compute.assert_called_once()


if __name__ == "__main__":
    unittest.main()
