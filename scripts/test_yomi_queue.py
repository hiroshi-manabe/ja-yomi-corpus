"""Exercise group readiness and the replenishment threshold."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from run_yomi_queue import tick
from yomi_api_cache import json_bytes


def group(root, slot, *, started=False):
    path = root / f"group-{slot:03d}"
    path.mkdir()
    entries = [dict(number=slot * 10 + i) for i in range(10)]
    (path / "numbering.json").write_bytes(json_bytes(entries))
    if started:
        (path / "started").touch()
    return path


def visible(size):
    return [dict(number=i, state="bulk", count=1) for i in range(100, 100 + size)]


class QueueTests(unittest.TestCase):
    def test_pipeline_upgrade_only_applies_to_new_groups(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            old = group(root, 1, started=True)
            new = group(root, 2)
            pipeline = root / "next-pipeline"
            index = dict(annotation_queue="current", documents=visible(183))
            with (patch("run_yomi_queue.live_index", return_value=index),
                  patch("run_yomi_queue.advance_group") as advance,
                  patch("run_yomi_queue.subprocess.run") as subprocess_run):
                tick(root, root / "checkout", "current", root / "lexicon.json", pipeline)
                tick(root, root / "checkout", "current", root / "lexicon.json", root / "later-pipeline")
            self.assertFalse((old / "pipeline-directory.txt").exists())
            self.assertEqual((new / "pipeline-directory.txt").read_text(), str(pipeline))
            self.assertEqual([call.args[0] for call in advance.call_args_list], [old, old])
            self.assertEqual([call.kwargs["cwd"] for call in subprocess_run.call_args_list], [pipeline, pipeline])
            for call in subprocess_run.call_args_list:
                self.assertIn(str(new.resolve()), call.args[0])
                self.assertIn("current", call.args[0])

    def test_waiting_groups_reserve_slots_and_top_up_in_tens(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            one, two = [group(root, slot, started=True) for slot in (0, 1)]
            three, four = [group(root, slot) for slot in (2, 3)]
            index = dict(annotation_queue="current", documents=visible(176))
            with patch("run_yomi_queue.live_index", return_value=index), patch("run_yomi_queue.advance_group") as advance:
                tick(root, root / "checkout", "current", root / "lexicon.json")
            self.assertEqual([call.args[0] for call in advance.call_args_list], [one, two, three])
            self.assertTrue((three / "started").exists())
            self.assertFalse((four / "started").exists())

    def test_bootstrap_ignores_old_queue_and_can_advance_later_groups_after_failure(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            groups = [group(root, slot) for slot in range(4)]
            index = dict(documents=visible(200))
            with (patch("run_yomi_queue.live_index", return_value=index),
                  patch("run_yomi_queue.advance_group", side_effect=[ValueError("retry"), None, None]) as advance):
                tick(root, root / "checkout", "current", root / "lexicon.json")
            self.assertEqual([call.args[0] for call in advance.call_args_list], groups[:3])
            self.assertFalse((groups[3] / "started").exists())

    def test_detailed_and_excluded_rows_do_not_fill_the_bulk_queue(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            one = group(root, 0)
            entries = visible(199)
            entries += [dict(number=1, state="detail", count=1), dict(number=2, state="excluded", count=0)]
            index = dict(annotation_queue="current", documents=entries)
            with patch("run_yomi_queue.live_index", return_value=index), patch("run_yomi_queue.advance_group") as advance:
                tick(root, root / "checkout", "current", root / "lexicon.json")
            self.assertEqual(advance.call_count, 1)
            self.assertEqual(advance.call_args.args[0], one)


if __name__ == "__main__":
    unittest.main()
