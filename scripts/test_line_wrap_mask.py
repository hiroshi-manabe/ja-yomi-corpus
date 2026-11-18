import itertools
import tempfile
import unittest
from contextlib import ExitStack, redirect_stdout
import io
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import line_wrap_candidate as original
import line_wrap_mask as mask
import line_wrap_profile as decision
import passage_methods
import selection_manifest as manifest
import source_snapshot as source


REAL_TEXT_READER = mask.TextShardReader


class FixtureReader:
    def __init__(self, groups, docs):
        self.groups = groups
        self.docs = docs

    def __enter__(self):
        return self

    def __exit__(self, *_):
        pass

    def rows(self, number, columns):
        assert columns == ("text",)
        group = self.groups[number]
        for row in range(group.first_row, group.first_row + group.rows):
            yield row, {"text": self.docs[row]}


class DecisionTest(unittest.TestCase):
    def test_fast_precheck_is_necessary_for_the_original_frozen_match(self):
        previous = ["この村の川は", "この地方でも", "急に見ないと", "こんにちは", "こんばんは",
                    "項目を利用するには", "【この本は", "難しい。", "試す人は"]
        gaps = ["\n", "\t\r\n　", "　　\r\t", "\n\n", " ", "\u00a0\n", "\n" + " " * 1600]
        for left, gap, right in itertools.product(previous, gaps, ["あります。", "「あった。」"]):
            text = left + gap + right
            if original.flags(left, gap, right):
                self.assertTrue(decision.possible_start(text, len(left + gap)))
        for gap in gaps[:3]:
            left = "その日は"
            text = left + gap + "雨が降った。"
            parts = list(passage_methods.source_fragments(text))
            self.assertTrue(decision.flags(parts, (), 1, text))
            self.assertFalse(decision.flags(parts, (0,), 1, text))
            self.assertFalse(decision.flags(parts, (1,), 1, text))
        for left, expected in [("こんにちは", False), ("皆さんこんにちは", True), ("こんばんは", True)]:
            text = left + "\n次に進みます。"
            self.assertEqual(decision.flags(list(passage_methods.source_fragments(text)), (), 1, text), expected)

    def test_prefilter_matches_full_original_segmentation_and_privacy(self):
        doc = "この地方では\nこれは独立しています。\nこの地域は　\r\n　大雪が降りました。\nこんにちは\n今日は快晴です。"
        parts = list(passage_methods.source_fragments(doc))
        entries = [manifest.Entry.from_text(0, f.start, f.end, doc) for f in parts]
        hidden = decision.privacy_context.withheld_fragment_indices(doc, parts)
        expected = [i for i in range(len(parts)) if decision.flags(parts, hidden, i, doc)]
        self.assertEqual(len(expected), 1)
        self.assertEqual(decision.excluded_ordinals(doc, list(enumerate(entries))), expected)
        wrong = manifest.Entry(0, entries[0].start, entries[0].end, b"z" * 16)
        with self.assertRaisesRegex(ValueError, "pinned text recovery"):
            decision.excluded_ordinals(doc, [(0, wrong)])


class MaskPipelineTest(unittest.TestCase):
    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.root = Path(self.stack.enter_context(tempfile.TemporaryDirectory()))
        self.stack.enter_context(redirect_stdout(io.StringIO()))
        self.q5 = self.root / "q5"
        self.dst = self.root / "mask"
        self.docs = ["その森は\n広く深い。", "こんにちは\n今日は晴れています。", "既に十分だ。", "小さい町の人は\n駅で待った。", "最後の資料。"]
        self.groups = [source.Group(0, 0, 2), source.Group(1, 2, 1), source.Group(2, 3, 2)]
        self.shard = source.Shard(0, 0, "fixture", 2000, 5, 3, 16, "a" * 64)
        self.reader = FixtureReader(self.groups, self.docs)
        self.stack.enter_context(patch.object(mask, "TextShardReader", return_value=self.reader))
        self.stack.enter_context(patch.object(source, "shards", return_value=[self.shard]))
        settings = {"source": source.REVISION, "method": "precision_refinement", "base_policy": "a" * 64,
                    "rules_sha256": mask.precision_policy.rule_hashes()}
        self.policy = manifest.initialize(self.q5, settings)
        self.stack.enter_context(patch.object(mask, "Q5", self.policy))
        self.rows = {}
        with manifest.ShardManifest(self.q5, self.shard, self.policy) as saved:
            for g in self.groups:
                if g.number == 1:
                    saved.mark_outside_frame([g])
                    self.rows[g.number] = []
                    continue
                entries = []
                for row in range(g.first_row, g.first_row + g.rows):
                    text = self.docs[row]
                    last = list(passage_methods.source_fragments(text))[-1]
                    entries.append(manifest.Entry.from_text(row, last.start, last.end, text))
                saved.write_group(g, entries, visited_rows=g.rows)
                self.rows[g.number] = entries
            self.summary = saved.summary()
        (self.q5 / "provenance").mkdir()
        mask.publish(self.q5 / "provenance/000.json", {"base": {"number": 0}, "refined": self.summary})
        self.inventory = manifest._inventory(self.q5, self.policy, False)
        mask.publish(self.q5 / "refinement.json", {"policy_sha256": self.policy, "base_policy": "a" * 64,
                     "inventory_sha256": mask.fingerprint(self.inventory), "sentences": 4, "shards": 1})

    def test_collection_verification_source_replay_and_both_consumers(self):
        output = mask.collect(self.q5, self.dst)
        self.assertTrue(output["complete"])
        self.assertEqual(output["excluded"], 2)
        proof = mask.verify(self.dst, self.q5, self.policy, self.inventory)
        self.assertEqual((proof["groups"], proof["upstream"], proof["excluded"], proof["remaining"]), (3, 4, 2, 2))
        self.assertEqual(proof["shards"][0]["shard_sha256"], self.summary["logical_sha256"])
        self.assertFalse({"ordinals", "blocks", "row", "digest"}.intersection(proof["shards"][0]))
        self.assertEqual(mask.read(self.dst / "proof.json"), proof)
        with mask.open_shard(self.dst, self.q5, self.shard, self.policy) as reader:
            self.assertEqual(reader.receipt, proof["shards"][0])
            self.assertEqual(reader.nonempty_groups(), (0, 2))
            self.assertEqual(reader.for_group(self.groups[0], self.rows[0]), self.rows[0][1:])
            self.assertEqual(reader.for_group(self.groups[1], []), [])
            self.assertEqual(reader.for_group(self.groups[2], self.rows[2]), self.rows[2][1:])
            with self.assertRaises(ValueError):
                reader.for_group(self.groups[0], self.rows[0][1:])
            with self.assertRaises(ValueError):
                reader.for_group(source.Group(0, 1, 2), self.rows[0])
        with patch.object(mask, "TextShardReader", side_effect=AssertionError("Source opened on verified resume")):
            self.assertEqual(mask.collect(self.q5, self.dst), output)
        self.assertEqual(mask.collect(self.q5, self.dst, replay=True), output)
        with self.assertRaises(ValueError):
            mask.verify(self.dst, self.q5, self.policy, dict(self.inventory, sentences=3))
        (self.q5 / "provenance/000.json").write_text('{"base":{"number":0},"refined":{}}')
        with self.assertRaisesRegex(ValueError, "completion receipt"):
            mask.collect(self.q5, self.dst)

    def test_mask_waits_for_ready_upstream_and_does_not_write_partial_output(self):
        (self.q5 / "provenance/000.json").unlink()
        out = mask.collect(self.q5, self.dst, limit=1)
        self.assertEqual(out, {"complete": False, "verified_shards": 0, "total_shards": 1})
        self.assertFalse((self.dst / "shard-000.json").exists())
        mask.publish(self.q5 / "provenance/000.json", {"base": {"number": 0}, "refined": self.summary})
        self.reader.docs[0] = "この文章は\n別な文章です。"
        with self.assertRaises(ValueError):
            mask.collect(self.q5, self.dst)
        self.assertFalse((self.dst / "shard-000.json").exists())
        self.assertFalse((self.dst / "proof.json").exists())

    def test_single_column_prefetch_is_exact_and_cache_dies_after_the_group(self):
        chunk = SimpleNamespace(path_in_schema="text", file_path=None, dictionary_page_offset=30,
                                data_page_offset=45, total_compressed_size=25)
        group_meta = SimpleNamespace(num_columns=1, column=lambda _: chunk)
        reader = REAL_TEXT_READER.__new__(REAL_TEXT_READER)
        reader.parquet = SimpleNamespace(metadata=SimpleNamespace(row_group=lambda _: group_meta))
        reader.shard = self.shard
        fetched = []
        reader.source = SimpleNamespace(window=None, fetch=lambda a, b: fetched.append((a, b)) or b"x" * (b - a))
        def decode(instance, _, columns):
            self.assertEqual(columns, ("text",))
            self.assertEqual(instance.source.window, (30, b"x" * 25))
            yield 0, {"text": "資料です。"}
        with patch.object(source.ShardReader, "rows", decode):
            self.assertEqual(len(list(reader.rows(0))), 1)
        self.assertEqual(fetched, [(30, 55)])
        self.assertIsNone(reader.source.window)


if __name__ == "__main__":
    unittest.main()
