import unittest
from unittest.mock import patch

from build_yomi_pages import record_name_search_ranges, span_evidence_index
from yomi_batch_requests import BatchPending
from yomi_name_readings import document_names, run
from yomi_reading_pilot import prefill_name_readings
from yomi_reading_review import confirmed_search_evidence


class SurnameReuseTest(unittest.TestCase):
    def setUp(self):
        self.sentences = {"1": "高橋 学が登壇。", "2": "高橋の講演。"}
        self.surname = dict(surface="高橋", parts=["高橋"], lines=[2], clue="高橋学の姓。", decision="SEARCH")
        self.full = dict(surface="高橋 学", parts=["高橋", "学"], lines=[1], decision="SEARCH")
        self.entries = [self.surname, self.full]
        self.result = dict(identity="MATCHED", readings=["タカハシ", "マナブ"], search_count=2,
                           findings_ja="大学の名簿に「たかはし・まなぶ」と記載。",
                           citations=[dict(url="https://example.org/list")], cached=False, usage={"input_tokens": 3})
        self.search = self.enterContext(patch("yomi_name_readings.lookup"))
        self.search.side_effect = lambda s, *_: self.result if s == "高橋 学" else dict(identity="UNVERIFIED")
        self.enterContext(patch("yomi_name_readings.chat_query", return_value=((self.entries, {}), False)))

    def test_surname_first_keeps_source_citation_and_span_without_billing_twice(self):
        rows = [dict(number=int(n), text=t, status="draft", units=[]) for n, t in self.sentences.items()]
        rows[1]["units"] = [dict(number="1", span=[0, 2], surface="高橋", method="api")]
        doc = dict(sentences=[dict(number=1, start=0), dict(number=2, start=9)])
        prefills, receipts = run(rows, dict(documents=[doc]), object())
        self.assertEqual(self.search.call_count, 1)
        names = receipts[0]["names"]
        self.assertEqual(names["高橋 学"]["lookup"], self.result)
        reuse = names["高橋"]["lookup"]
        self.assertEqual(reuse["reused_from"], "高橋 学")
        self.assertTrue(reuse["cached"])
        self.assertIsNone(reuse["usage"])
        self.assertEqual(reuse["readings"], ["タカハシ"])
        ranges = {}
        record_name_search_ranges(dict(sentences=rows), dict(rows=rows, name_readings=receipts), ranges)
        self.assertEqual(ranges["2"], [[0, 2, True]])
        prefill_name_readings(rows, prefills)
        unit, = rows[1]["units"]
        self.assertEqual((unit["method"], unit["reading"]), ("verified_name", "タカハシ"))
        note = confirmed_search_evidence(dict(unit["name_evidence"], reading=unit["reading"]), unit["reading"])
        self.assertEqual(note["note_ja"], self.result["findings_ja"])
        self.assertEqual(note["sources"][0]["url"], "https://example.org/list")

    def test_full_name_gloss_survives_with_surname_only_span_and_reading(self):
        self.sentences["1"] = "高橋 学（たかはしまなぶ）が登壇。"
        self.result.update(citations=[], findings_ja="原文の読み。")
        names = document_names(self.sentences, object())["names"]
        self.assertEqual(self.search.call_count, 1)
        row = dict(number=2, text=self.sentences["2"], units=[dict(number="1", span=[0, 2], surface="高橋", method="api")])
        prefill_name_readings([row], {"2": {(0, 2): ("タカハシ", (0, 2), names["高橋"]["lookup"])}})
        note, = span_evidence_index(dict(rows=[row]))[2]
        self.assertEqual((note["span"], note["reading"]), ([0, 2], "タカハシ"))
        self.assertIn("高橋 学（たかはしまなぶ）", note["note_ja"])

    def assert_fallback(self):
        self.search.reset_mock()
        names = document_names(self.sentences, object())["names"]
        self.assertIn("高橋", [c.args[0] for c in self.search.call_args_list])
        self.assertEqual(names["高橋"]["readings"], [""])

    def test_ambiguous_identity_requires_own_lookup(self):
        for clue in ("", "講演の登壇者", "高橋学かは不明", "高橋学と同姓の社員", "高橋学とは別人"):
            with self.subTest(clue=clue):
                self.surname.update(clue=clue)
                self.assert_fallback()
        self.surname.update(clue="高橋学")
        self.sentences["1"] += "高橋健も出席。"
        self.entries.append(dict(surface="高橋健", parts=["高橋", "健"], lines=[1],
                                 decision="KNOWN", readings=["タカハシ", "ケン"], clue="著名人"))
        self.assert_fallback()

    def test_inconclusive_or_conflicting_evidence_requires_own_lookup(self):
        original = self.result
        for result in (dict(format_error=True), dict(original, identity="UNVERIFIED"),
                       dict(original, citations=[]), dict(original, readings=["タカハシ", ""]),
                       dict(original, findings_ja="Takahashi Manabu"),
                       dict(original, findings_ja="別のカタカナ表記はオオタカハシ。"),
                       dict(original, findings_ja="[たかはし](https://example.org/)")):
            with self.subTest(result=result):
                self.result = result
                self.assert_fallback()
        self.result = original
        self.sentences["2"] = "高橋（たかばし）の講演。"
        self.assert_fallback()

    def test_batch_waits_for_full_name_before_requesting_fallback(self):
        self.search.side_effect = BatchPending()
        with self.assertRaises(BatchPending):
            document_names(self.sentences, object())
        self.assertEqual([c.args[0] for c in self.search.call_args_list], ["高橋 学"])
        self.search.side_effect = [dict(identity="UNVERIFIED"), BatchPending()]
        with self.assertRaises(BatchPending):
            document_names(self.sentences, object())
        self.assertEqual([c.args[0] for c in self.search.call_args_list], ["高橋 学", "高橋 学", "高橋"])
