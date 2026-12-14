"""Exercise group readiness and the replenishment threshold."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from run_yomi_batch import build_new_documents, publish, tick as batch_tick
from run_yomi_queue import load, publish_prefetched, tick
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
    def test_new_bundle_forwards_each_documents_search_decisions(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            entries = [dict(number=n, display_number=n) for n in (1, 2)]
            expected = {f"{n}.1": {"number": n, "status": "resolved"} for n in (1, 2)}
            for n in (1, 2):
                directory = root / "receipts" / str(n)
                directory.mkdir(parents=True)
                row = dict(number=n, text="陽", status="draft")
                review = {"decisions": {f"{n}.1": expected[f"{n}.1"]}}
                (directory / "06-reading-review.json").write_bytes(json_bytes(dict(rows=[row], reading_review=review)))
                (directory / "04-reading.json").write_bytes(json_bytes(dict(rows=[row])))
                (directory / "07-dictionary-candidates.json").write_bytes(json_bytes(dict(candidates={})))

            def build(reviewed, drafts, source, numbering, path, **options):
                self.assertEqual(reviewed["reading_review"]["decisions"], expected)
                path.mkdir()

            with patch("run_yomi_batch.build", side_effect=build) as builder:
                build_new_documents(root, entries)
            builder.assert_called_once()

    def test_skipped_and_active_rows_keep_shared_search_and_name_notes_through_publication(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            pages = root / "checkout" / "docs"
            pages.mkdir(parents=True)
            (pages / "index.json").write_bytes(json_bytes(dict(documents=[])))
            entries = []
            for n, reading in enumerate(("アサヒ", "ヨウ"), 1):
                numbers = [2 * n - 1, 2 * n]
                entries.append(dict(number=n, display_number=n, sentences=numbers))
                directory = root / "receipts" / str(n)
                directory.mkdir(parents=True)
                units = [dict(surface="夏目", reading="ナツメ", span=[0, 2], method="verified_name"),
                         dict(surface="陽", reading=reading, span=[2, 3], number="1", method="api")]
                drafts = [dict(number=i, text="夏目陽", status="draft", units=units,
                               sudachi_baseline=dict(units=[[0, 2, "夏目"], [2, 3, "陽"]]),
                               ruby=[dict(span=u["span"], reading=u["reading"]) for u in units]) for i in numbers]
                lines = list(map(str, numbers))
                names = {"夏目": dict(parts=["夏目"], readings=["ナツメ"], decision="KNOWN", lines=lines)}
                draft = dict(rows=drafts, name_readings=[dict(numbers=lines, names=names)])
                skipped = dict(number=numbers[1], text="夏目陽", status="skip_source",
                               restorable=dict(draft=drafts[1], row=drafts[1]))
                web = dict(reading=reading, search_count=1, findings_ja="読みを確認。",
                           citations=[dict(url=f"https://example.test/{n}", title="資料")])
                note = dict(web=web, reading=reading, occurrences=[[i, 2, 3] for i in numbers])
                reviewed = dict(rows=[drafts[0], skipped], repeated_search_evidence=[note])
                (directory / "04-reading.json").write_bytes(json_bytes(draft))
                (directory / "06-reading-review.json").write_bytes(json_bytes(reviewed))
                (directory / "07-dictionary-candidates.json").write_bytes(json_bytes(dict(candidates={})))

            def check(bundle):
                for n in (1, 2):
                    normal, skipped = load(bundle / f"documents/{n}.json")["sentences"]
                    self.assertEqual(skipped["status"], "skip_source")
                    for row in (normal, skipped["restorable"]):
                        self.assertEqual(row["known_names"][0]["span"], [0, 2])
                        note, = row["search_evidence"]
                        self.assertEqual(note["span"], [2, 3])
                        self.assertEqual(note["sources"][0]["url"], f"https://example.test/{n}")

            with (patch("build_yomi_pages.annotation_dictionary") as dictionary,
                  patch("build_yomi_pages.collect_dictionary_evidence", return_value={}),
                  patch("build_yomi_pages.load_ruby_dictionary", return_value={}),
                  patch("run_yomi_batch.annotation_dictionary", dictionary),
                  patch("run_yomi_batch.git", return_value=""),
                  patch("run_yomi_batch.urlopen", side_effect=lambda *a, **kw: (pages / "index.json").open("rb"))):
                bundle = build_new_documents(root, entries)
                check(bundle)
                publish(root, pages.parent, entries, bundle, preserve_annotations=True)
                check(pages)

    def test_configured_target_starts_a_group_below_500_only(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            first, second = (group(root, i) for i in range(2))
            with (patch("run_yomi_queue.live_index") as live,
                  patch("run_yomi_queue.advance_group") as advance):
                live.return_value = dict(annotation_queue="current", documents=visible(500))
                tick(root, root / "checkout", "current", root / "lexicon.json", ready_target=500)
                advance.assert_not_called()
                live.return_value["documents"][-1]["skipped"] = True
                tick(root, root / "checkout", "current", root / "lexicon.json", ready_target=500)
            self.assertTrue((first / "started").exists())
            self.assertFalse((second / "started").exists())
            advance.assert_called_once()

    def test_prefetched_groups_publish_together_even_when_the_bulk_queue_is_full(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            entries = [dict(number=n, display_number=n + 300) for n in range(20)]
            for slot in range(3):
                path = group(root, slot)
                if slot == 2:
                    continue
                (path / "numbering.json").write_bytes(json_bytes(entries[slot * 10:slot * 10 + 10]))
                (path / "prefetched.json").write_bytes(json_bytes({"documents": 10, "bundle": "new-documents"}))
                (path / "new-documents/documents").mkdir(parents=True)
                (path / "new-documents/index.json").write_bytes(json_bytes({
                    "documents": entries[slot * 10:slot * 10 + 10], "dictionary_proposals": {"term": [slot]},
                }))
            index = dict(annotation_queue="current", documents=visible(200))

            def publish(stage, repo, numbering, additions, **options):
                self.assertEqual(numbering, entries)
                self.assertEqual(load(additions / "index.json")["dictionary_proposals"], {"term": None})
                self.assertTrue((stage / "receipts/0").is_symlink())
                self.assertTrue(options["preserve_annotations"])

            with (patch("run_yomi_queue.PAGES_LOCK", root / "pages.lock"),
                  patch("run_yomi_queue.REVIEW_IMPORT", root),
                  patch("run_yomi_queue.live_index", return_value=index),
                  patch("run_yomi_queue.git", return_value=json_bytes(index)),
                  patch("run_yomi_queue.publish", side_effect=publish) as promotion,
                  patch("run_yomi_queue.advance_group") as advance):
                tick(root, root / "checkout", "current", root / "lexicon.json", prefetch_spool=root)
                self.assertFalse(publish_prefetched(root, root / "checkout", "current", root / "lexicon.json",
                                                    {entry["number"]: entry for entry in entries}))
            promotion.assert_called_once()
            advance.assert_not_called()

    def test_local_queue_skips_finished_groups_and_uses_its_own_capacity(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            groups = [group(root, slot) for slot in range(7)]
            (groups[0] / "prefetched.json").touch()
            (groups[1] / "started").touch()
            with (patch("run_yomi_queue.live_index") as live,
                  patch("run_yomi_queue.advance_group") as advance):
                tick(root, None, None, root / "lexicon.json", local_only=True, max_in_flight=4)
            live.assert_not_called()
            self.assertEqual([call.args[0] for call in advance.call_args_list], groups[1:5])
            self.assertTrue(all(call.kwargs == {"local_only": True} for call in advance.call_args_list))
            self.assertFalse((groups[5] / "started").exists())

    def test_local_batch_marks_a_built_bundle_without_publishing(self):
        with TemporaryDirectory() as temp:
            directory = group(Path(temp), 1)
            bundle = directory / "new-documents"
            with (patch("run_yomi_batch.BatchRequests") as batch,
                  patch("run_yomi_batch.run_documents", return_value=10),
                  patch("run_yomi_batch.build_new_documents", return_value=bundle) as build,
                  patch("run_yomi_batch.publish") as publish):
                batch.return_value.collect.return_value = False
                batch.return_value.pending = {}
                batch_tick(directory, None, 10, local_only=True)
                batch_tick(directory, None, 10, local_only=True)
            build.assert_called_once()
            publish.assert_not_called()
            self.assertEqual((directory / "prefetched.json").read_bytes(),
                             json_bytes({"documents": 10, "bundle": bundle.name}))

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
                self.assertEqual(call.args[0][2:], [str(new.resolve()), "--local-only", "--workers", "10"])

    def test_finished_pinned_batch_uses_current_publication(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            started = group(root, 1, started=True)
            pipeline, repo, lexicon = (root / name for name in ("pinned", "checkout", "lexicon.json"))
            (started / "pipeline-directory.txt").write_text(str(pipeline))
            (started / "prefetched.json").write_bytes(json_bytes({"documents": 10, "bundle": "new-documents"}))
            index = dict(annotation_queue="current", documents=visible(200))
            with (patch("run_yomi_queue.live_index", return_value=index),
                  patch("run_yomi_queue.subprocess.run") as subprocess_run,
                  patch("run_yomi_queue.publish_ready") as publish):
                tick(root, repo, "current", lexicon)
            self.assertIn("--local-only", subprocess_run.call_args.args[0])
            publish.assert_called_once_with(started, repo, load(started / "numbering.json"),
                                            started / "new-documents", publication_lexicon=lexicon,
                                            sync_pages=True, generation="current")

    def test_prefetch_through_respects_capacity_then_returns_to_normal_target(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            groups = [group(root, slot) for slot in range(3)]
            for directory in groups:
                path = directory / "numbering.json"
                entries = load(path)
                for entry in entries:
                    entry["display_number"] = 2781 + entry["number"]
                path.write_bytes(json_bytes(entries))
            index = dict(annotation_queue="current", documents=visible(500))

            def advance():
                tick(root, root / "checkout", "current", root / "lexicon.json",
                     ready_target=500, prefetch_through=2800, max_in_flight=1)

            with patch("run_yomi_queue.live_index", return_value=index), patch("run_yomi_queue.advance_group"):
                for directory in groups[:2]:
                    advance()
                    active = [g for g in groups if (g / "started").exists() and not (g / "published.json").exists()]
                    self.assertEqual(active, [directory])
                    (directory / "published.json").touch()
                    index["documents"].extend(dict(**item, state="bulk", count=1)
                                              for item in load(directory / "numbering.json"))
                advance()
                self.assertFalse((groups[2] / "started").exists())
                index["documents"] = index["documents"][21:]
                advance()
                self.assertTrue((groups[2] / "started").exists())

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
