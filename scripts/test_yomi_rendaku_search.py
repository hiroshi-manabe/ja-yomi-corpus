import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from run_yomi_batch import verify_first_rendaku
from yomi_rendaku_search import FIRST_RENDAKU_REVIEW, apply_result, targets


def result(reading="ブソク", note="睡眠不足（すいみんぶそく）", citations=True):
    refs = [{"type": "url_citation", "url": "https://example.org/source"}] if citations else []
    return dict(status="completed", output=[
        dict(type="web_search_call", status="completed", action=dict(type="search")),
        dict(type="message", content=[dict(text=reading + "\n" + note, annotations=refs)])])


class RendakuSearchTest(TestCase):
    def setUp(self):
        self.unit = dict(start=2, end=4, surface="不足", reading="ブソク",
                         changes=[FIRST_RENDAKU_REVIEW, "other"])
        self.row = dict(status="draft", number=10, text="睡眠不足です。",
                        units=[dict(start=0, end=2, surface="睡眠"), self.unit])
        self.doc = dict(number=2, sentences=[self.row])

    def test_blind_and_first_only(self):
        self.assertEqual(next(targets(self.doc))[2], ["睡眠不足", "睡眠⟦不足⟧です。"])
        self.assertTrue(apply_result(self.row, self.unit, result()))
        self.assertEqual(self.unit["changes"], ["other"])
        self.assertFalse(list(targets(self.doc)))
        note, = self.row["search_evidence"]
        self.assertTrue(note["rendaku_confirmed"])
        self.assertEqual(note["span"], [2, 4])
        self.assertTrue(note["sources"])

    def test_uncorroborated(self):
        for response in (result("UNVERIFIED"), result(note="別の読みもあります。"),
                         result(note="[link](https://example.org)", citations=False),
                         dict(result(), status="incomplete"), dict(result(), output=result()["output"][1:])):
            self.assertFalse(apply_result(self.row, self.unit, response))
            self.assertIn(FIRST_RENDAKU_REVIEW, self.unit["changes"])

    def test_disagreement(self):
        self.assertTrue(apply_result(self.row, self.unit, result("フソク")))
        self.assertEqual(self.unit["reading"], "ブソク")
        self.assertIn(FIRST_RENDAKU_REVIEW, self.unit["changes"])
        note, = self.row["search_evidence"]
        self.assertFalse(note["rendaku_confirmed"])
        self.assertIn("フソク", note["note_ja"])

    def test_publish_waits_for_batch_then_reuses_result(self):
        from yomi_api_cache import APIQueryCache
        with TemporaryDirectory() as tmp, patch("run_yomi_batch.BatchRequests") as batch:
            cache = APIQueryCache(Path(tmp) / "cache")
            transport = batch.return_value
            transport.collect.return_value = False
            transport.pending = {"pending": True}
            from yomi_batch_requests import BatchPending
            transport.side_effect = [BatchPending(), result()]
            entries = {2: {}}
            with patch("run_yomi_batch.yomi_api_cache.APIQueryCache", return_value=cache):
                self.assertFalse(verify_first_rendaku(tmp, {2: self.doc}, entries))
                transport.submit_pending.assert_called_once()
                self.assertNotIn("ブソク", json.loads(transport.call_args.args[1]["input"])[1])
                transport.pending = {}
                self.assertTrue(verify_first_rendaku(tmp, {2: self.doc}, entries))
                self.assertEqual(entries[2]["revision"], self.doc["revision"])
                self.assertEqual(self.unit["changes"], ["other"])
