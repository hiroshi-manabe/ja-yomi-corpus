from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import run_yomi_reserve as reserve


def examples(first, count):
    for i in range(first, first + count):
        doc = dict(id=str(i), text="あいうえお")
        yield doc, [dict(id=str(i), start=n, end=n+1, text=c) for n, c in enumerate(doc["text"])], "policy"


class ReserveTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.settings = dict(generation="test", prefetch_through=10, ready_target=500)
        (self.root / "queue.json").write_bytes(reserve.json_bytes(self.settings))
        reserve.install(self.root, self.settings, (0, 0, 100, 500, 0), list(examples(1, 10)))
        (self.root / "group-001/started").touch()

    @patch.object(reserve, "live_index", return_value=dict(annotation_queue="test", documents=[]))
    def test_resume_only_counts_unstarted_and_keeps_api_limits(self, live):
        def source(diag, after):
            return examples(after + 1, 25)
        with patch.object(reserve, "candidates", side_effect=source) as select:
            reserve.refill(self.root, 20)
            reserve.refill(self.root, 20)
            self.assertEqual(select.call_count, 1)
            (self.root / "group-002/started").touch()
            reserve.refill(self.root, 20)
        self.assertEqual(reserve.available(self.root), 20)
        self.assertEqual(reserve.inventory(self.root, self.settings), (40, 40, 140, 700, 4))
        self.assertEqual(reserve.load(self.root / "queue.json"), self.settings)
        self.assertEqual(reserve.load(self.root / "group-004/sentences.json")["rows"][-1],
                         dict(number=700, text="お"))

    @patch.object(reserve, "live_index", return_value=dict(annotation_queue="test", documents=[]))
    def test_drop_incomplete_tail_and_retry_after_last_installed_id(self, live):
        with patch.object(reserve, "candidates", return_value=examples(11, 17)):
            reserve.refill(self.root, 20)
        self.assertEqual(reserve.inventory(self.root, self.settings)[1], 20)
        self.assertEqual(reserve.available(self.root), 10)

    def test_invalid_offsets_never_install(self):
        batch = list(examples(11, 10))
        batch[-1][1][-1]["end"] = 4
        with self.assertRaises(ValueError):
            reserve.install(self.root, self.settings, (10, 10, 110, 550, 1), batch)
        self.assertFalse((self.root / "group-002").exists())

    def test_reuse_only_unscheduled_windows_from_same_frame(self):
        import gzip
        import quality_policy
        diag = self.root
        queue = diag / "pilot/queue"
        queue.mkdir(parents=True)
        pin = dict(pools=["a"], available_documents=20)
        path = diag / "sudachi-segmentation-preflight-100000"
        path.mkdir()
        (path / "draw.json").write_bytes(reserve.json_bytes(pin))
        pool = diag / "retained-sentence-audit-20261123/a"
        pool.mkdir(parents=True)
        docs = {d["id"]: d for d, _, _ in examples(1, 20)}
        (pool / "raw.json.gz").write_bytes(gzip.compress(reserve.json_bytes(dict(documents=docs))))
        windows = [(int(d["id"]), rows) for d, rows, _ in examples(1, 20)]
        (queue / "selection-tail.json").write_bytes(reserve.json_bytes(dict(
            pin=pin, first=1, last=20, policy=quality_policy.policy_sha256(), windows=windows)))
        self.assertEqual([int(d["id"]) for d, _, _ in reserve.candidates(queue, 10)], list(range(11, 21)))
