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

    def candidate(self, mode, *, name=None, workers=1, **options):
        dest = self.root / (name or mode)
        args = SimpleNamespace(directory=self.frame, output=dest, seed=self.seed, stride=self.stride, shards=None,
                               workers=workers, stage="select", templates=mode, limit_per_shard=None, method="strict",
                               fluency_model=None, **options)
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

    def test_per_document_draw_is_nested_and_replayable(self):
        spans = [(i * 10, i * 10 + 5) for i in range(10)]
        draw = job._cap_spans(17, spans, 3, job.SAMPLE_SEED)
        self.assertEqual(draw, [(0, 5), (20, 25), (70, 75)])
        self.assertEqual(draw, job._cap_spans(17, spans[::-1], 3, job.SAMPLE_SEED))
        self.assertTrue(set(job._cap_spans(17, spans, 1, job.SAMPLE_SEED)) <= set(draw))
        self.assertNotEqual(draw, job._cap_spans(18, spans, 3, job.SAMPLE_SEED))
        self.assertNotEqual(draw, job._cap_spans(17, spans, 3, job.SAMPLE_SEED + 1))
        self.assertEqual(job._cap_spans(17, spans, None, job.SAMPLE_SEED), spans)
        self.assertEqual(job._cap_spans(17, spans, 12, job.SAMPLE_SEED), spans)
        self.assertEqual(job._cap_spans(17, spans, 0, job.SAMPLE_SEED), [])

    def test_cap_applies_after_selection_and_is_bound_to_the_policy(self):
        plain, unbounded, _ = self.candidate("none")
        self.assertNotIn("document_cap", json.loads((plain / "policy.json").read_bytes()))
        self.assertEqual(unbounded, self.candidate("none", sample_seed=651)[1])
        dest, policy, status = self.candidate("none", name="one", per_document=1, workers=2)
        self.assertNotEqual(policy, unbounded)
        config = json.loads((dest / "policy.json").read_bytes())["document_cap"]
        self.assertEqual((config["limit"], config["seed"]), (1, job.SAMPLE_SEED))
        self.assertEqual(status["sentences"], 2)
        for shard in self.shards:
            with manifest.ShardManifest(plain, shard, unbounded, readonly=True) as full:
                rows = [e for _, entries, _ in full.blocks() for e in entries]
            with manifest.ShardManifest(dest, shard, policy, readonly=True) as capped:
                picked = [e for _, entries, _ in capped.blocks() for e in entries]
            self.assertEqual(len(picked), 1)
            self.assertIn(picked[0], rows)
            expected = job._cap_spans(picked[0].row, [(e.start, e.end) for e in rows], 1, job.SAMPLE_SEED)
            self.assertEqual(expected, [(picked[0].start, picked[0].end)])
        self.visits.clear()
        self.assertEqual(status, self.candidate("none", name="one", per_document=1, workers=1)[2])
        self.assertFalse(self.visits)
        for settings in ({"per_document": 2}, {"per_document": 1, "sample_seed": 731}):
            with self.assertRaisesRegex(ValueError, "policy.json"):
                self.candidate("none", name="one", **settings)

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
