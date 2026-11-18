"""Test optional evidence, frame accounting, interrupted work, and the review gate together."""

import json
import tempfile
import unittest
from contextlib import contextmanager, redirect_stdout
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import collect_selection as job
import selection_manifest as manifest
import source_snapshot as source
import template_index as templates


class SelectionTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.frame = self.root / "inventory"
        self.shards = [source.Shard(i, 2 * i, f"{i}.parquet", 500, 2, 2, 50, str(i) * 64) for i in range(2)]
        self.seed, self.stride = 21, 2
        self.samples = [job.frame_groups(s, self.seed, self.stride) for s in self.shards]
        self.documents = {}
        self.visits = []
        self.a = "この春、長野市で楽しめるイベントをご紹介します。"
        self.b = self.a.replace("長野", "函館")
        self.solo = "先週、長野市で開かれた展示会が好評を集めました。"
        self.private = self.solo.replace("長野", "函館") + "架空名さんが診断を受けました。"
        description = "土曜日の午後には図書館で本を読みました。翌朝は公園へ散歩に出かけました。"
        for i, s in enumerate(self.shards):
            g, = self.samples[i]
            self.documents[s.first_row + g] = description + (self.a + self.solo if i == 0 else "")
            self.documents[s.first_row + 1 - g] = self.private if i == 0 else self.b
        stack = [patch.object(source, "shards", return_value=self.shards),
                 patch.object(source, "open_shard", side_effect=self.reader)]
        for stub in stack:
            stub.start()
            self.addCleanup(stub.stop)
        self.identity = job._recipe(self.frame, self.seed, self.stride)

    @contextmanager
    def reader(self, shard, **_):
        groups = [source.Group(i, shard.first_row + i, 1) for i in range(2)]

        def rows(g, columns=("text",), **_):
            self.visits.append((shard.number, g))
            i = shard.first_row + g
            yield i, {"text": self.documents[i]}
        yield SimpleNamespace(groups=groups, rows=rows, source=SimpleNamespace(bytes_received=1234))

    def candidate(self, mode):
        dest = self.root / mode
        args = SimpleNamespace(directory=self.frame, output=dest, seed=self.seed, stride=self.stride, shards=None,
                               workers=1, stage="select", templates=mode, limit_per_shard=None, method="strict",
                               fluency_model=None)
        # Use the same runner in-process to retain the fake source catalog.
        with patch.object(job.concurrent.futures, "ProcessPoolExecutor", job.concurrent.futures.ThreadPoolExecutor):
            with redirect_stdout(StringIO()):
                job.run_stage(args)
        status = manifest.candidate_status(dest)
        self.assertEqual(status["state"], "candidate")
        self.assertEqual(status["assessed_rows"], 2)
        self.assertEqual(status["outside_frame_rows"], 2)
        self.assertEqual(status["complete_shards"], 2)
        self.assertFalse((dest / "freeze.json").exists())
        return dest, status["policy_sha256"], status

    def test_deferred_geographic_check_and_truly_assessed_rows(self):
        plain, policy, before = self.candidate("none")
        expected_reads = [(s.number, self.samples[i][0]) for i, s in enumerate(self.shards)]
        self.assertEqual(self.visits, expected_reads)
        self.assertFalse((self.frame / "target").exists())
        self.assertFalse((self.frame / "witness").exists())
        self.visits.clear()
        self.assertEqual(self.candidate("none")[2], before)
        self.assertFalse(self.visits)  # Retries use committed spans and source frame receipts.
        with self.assertRaises(ValueError):
            self.candidate("corpus")
        for i, shard in enumerate(self.shards):
            job.target_shard(self.frame, shard, self.identity, self.samples[i], None)
        job._seal(self.frame, "target", self.identity, self.shards, self.seed, self.stride)
        with self.assertRaises(ValueError):
            self.candidate("corpus")
        for s in self.shards:
            job.witness_shard(self.frame, s, self.identity, range(s.groups), 1)
        with self.assertRaises(ValueError):
            self.candidate("corpus")  # Partial lookups cannot masquerade as whole-source evidence.
        for s in self.shards:
            result = job.witness_shard(self.frame, s, self.identity, range(s.groups), None)
            self.assertEqual(result["documents"], 1)
        path, _, after = self.candidate("corpus")
        with templates.TemplateIndex(self.frame / "witness-index.sqlite", corpus_id=self.identity, read_only=True) as index:
            self.assertTrue(index.is_template(self.a))
            self.assertFalse(index.is_template(self.solo))  # Excluded sensitive context cannot corroborate.
        self.assertEqual(before["sentences"] - after["sentences"], 1)
        self.assertFalse((path / "freeze.json").exists())
        with self.assertRaisesRegex(ValueError, "review"):
            manifest.freeze(plain, policy)
        review = {"policy_sha256": policy, "decision": "accept", "retained_review": "receipt-a",
                  "rejected_review": "receipt-b", "coverage_review": "receipt-c"}
        frozen = manifest.freeze(plain, policy, review=review)
        self.assertEqual(frozen["rows"], frozen["assessed_rows"] + frozen["outside_frame_rows"])
        self.assertEqual(frozen["assessed_rows"], 2)
        self.assertEqual(manifest.verify(plain, policy, replay=True), frozen)
        review["retained_review"] = "different-receipt"
        (plain / "quality-review.json").write_text(json.dumps(review))
        with self.assertRaises(ValueError):
            manifest.verify(plain, policy)

    def test_missing_or_wrong_frame_decision_cannot_freeze(self):
        policy = manifest.initialize(self.root, {"version": 2, "frame_recipe": {"seed": self.seed, "stride": 2}})
        for i, shard in enumerate(self.shards):
            with manifest.ShardManifest(self.root, shard, policy) as output, self.reader(shard) as r:
                expected = r.groups[self.samples[i][0]]
                other = r.groups[1 - expected.number]
                output.mark_outside_frame([expected])
                with self.assertRaises(ValueError):
                    output.process_group(r, expected, lambda row, data: [(0, 1)])
                output.process_group(r, other, lambda row, data: [(0, 1)])
                with self.assertRaises(ValueError):
                    output.mark_outside_frame([other])
        with self.assertRaisesRegex(ValueError, "frame"):
            manifest.freeze(self.root, policy)


if __name__ == "__main__":
    unittest.main()
