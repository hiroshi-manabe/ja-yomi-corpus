"""Only reviewers may opt into ruby on an individual Arabic digit run."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from uuid import uuid4

from sudachipy import Dictionary

from apply_yomi_review_issue import apply, candidate_vote_key, published_reading_frequencies, updated_unit
from yomi_api_cache import json_bytes


WORD, DIGITS, SOUND = "サイボーグ", "009", "ゼロゼロナイン"
NAME, READING = WORD + DIGITS, WORD + SOUND
SPAN = [0, len(NAME)]
PARTS = [dict(surface=WORD, reading=WORD), dict(surface=DIGITS, reading=SOUND)]
APPROVE = dict(op="approve_bulk", doc=1)


def sentence(number=1, surface=NAME, reading=READING):
    unit = updated_unit(surface, reading, 0, lambda _: (), {})
    return dict(number=number, text=surface, status="draft", units=[unit])


def candidate(row):
    unit, = row["units"]
    surface, reading = unit["surface"], unit["reading"]
    proposal = dict(lemma=surface, reading=reading, pos=["名詞", "固有名詞", "一般", "*", "*", "*"])
    badge = dict(kind="candidate", surface=surface, reading=reading, span=[0, len(surface)],
                 decision=dict(proposal=proposal, label="固有名詞", reason="作品名"))
    row["dictionary"] = [badge]
    return dict(disabled=[], enabled={candidate_vote_key(badge): proposal})


class DigitReadingIssueTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dictionary = Dictionary(dict="core")

    def setUp(self):
        self.bundle = Path(self.enterContext(TemporaryDirectory()))
        (self.bundle / "documents").mkdir()
        self.lexicon = self.bundle / "reviewed.json"
        self.lexicon.write_text("[]")
        self.enterContext(patch("apply_yomi_review_issue.annotation_dictionary", return_value=self.dictionary))

    def submit(self, doc, *ops, request=None, **fields):
        entry = dict(number=1, state=doc["state"], revision="old")
        (self.bundle / "index.json").write_bytes(json_bytes(dict(documents=[entry])))
        (self.bundle / "documents/1.json").write_bytes(json_bytes({**doc, **entry}))
        issue = dict(format="ja-yomi-review-issue-v1", submission=str(uuid4()), revisions={"1": "old"},
                     operations=list(ops), **fields)
        state = dict(boundary_history={})
        _, docs = apply(self.bundle, issue, {}, state, request=request or self.fail,
                        lexicon=self.lexicon, defer_dictionary=True)
        return docs[1], state["submissions"][issue["submission"]]

    def test_candidate_can_register_the_whole_name_with_or_without_digit_ruby(self):
        row = sentence()
        vote = candidate(row)
        doc = dict(sentences=[row], state="bulk", split_readings={})
        split = dict(op="split_dictionary_candidate", doc=1, sentence=1, span=SPAN, prior=READING,
                     reading=READING, cuts=[len(WORD)], units=PARTS)
        for sound in (None, SOUND):
            parts = [PARTS[0], dict(PARTS[1], reading=sound)]
            saved, receipt = self.submit(doc, dict(split, units=parts), APPROVE, dictionary_review=vote)
            self.assertEqual(saved["state"], "completed")
            digit = saved["sentences"][0]["units"][1]
            self.assertEqual((digit["start"], digit["end"], digit["reading"], digit["target"]),
                             (len(WORD), len(NAME), sound, bool(sound)))
            self.assertEqual(digit["ruby"], ((0, 3, SOUND),) if sound else ())
            self.assertEqual([item["reading"] for item in digit["choices"]], [SOUND, None] if sound else [])
            form, = receipt["dictionary_entries"]
            self.assertEqual(form["surface"], NAME)
            self.assertEqual(form["sudachi"]["reviewed_parts"], [[WORD, WORD], [DIGITS, SOUND]])
        for change in (dict(cuts=[4]), dict(units=[PARTS[0], dict(PARTS[1], reading="ゼロゼロキュウ")])):
            with self.assertRaisesRegex(ValueError, "selected reading or offsets"):
                self.submit(doc, dict(split, **change), APPROVE, dictionary_review=vote)

    def test_non_numeric_alternate_does_not_allow_changing_the_digit_sound(self):
        row = sentence(surface="東京０0９", reading="トウキョウ" + SOUND)
        candidate(row)
        doc = dict(sentences=[row], state="bulk", split_readings={"東京": ["トウケイ"], "０0９": ["キュウ"]})
        digit = dict(surface="０0９", reading=SOUND)
        base = [dict(surface="東京", reading="トウキョウ"), digit]
        parts = [dict(base[0], reading="トウケイ"), digit]
        split = dict(op="split_dictionary_candidate", doc=1, sentence=1, span=[0, 5],
                     prior="トウキョウ" + SOUND, reading="トウキョウ" + SOUND, cuts=[2], allocated=base, units=parts)
        saved, _ = self.submit(doc, split, APPROVE)
        self.assertEqual([unit["reading"] for unit in saved["sentences"][0]["units"]], ["トウケイ", SOUND])
        with self.assertRaisesRegex(ValueError, "candidate snapshot"):
            self.submit(doc, dict(split, units=[parts[0], dict(digit, reading="キュウ")]), APPROVE)

    def test_group_and_learned_boundary_edits_keep_explicit_digit_ruby(self):
        rows = [sentence(1), sentence(2), sentence(3)]
        rows[2]["learned_boundaries"] = [dict(span=SPAN, alternatives=[[PARTS[0], dict(PARTS[1], reading=None)]])]
        group = dict(surface=NAME, occurrences=[[i, *SPAN] for i in (1, 2)])
        doc = dict(sentences=rows, state="bulk", repeated_expressions=[group])
        edit = dict(op="replace_range", doc=1, span=SPAN, units=PARTS)
        linked = [dict(edit, sentence=i, group=NAME, individual=False) for i in (1, 2)]
        saved, _ = self.submit(doc, *linked, dict(edit, sentence=3, learned_boundary=True), APPROVE)
        for row in saved["sentences"]:
            self.assertEqual(row["units"][1]["ruby"], ((0, 3, SOUND),))

    def test_detail_and_completed_edits_cannot_register_or_teach_standalone_digits(self):
        row = dict(sentence(), detail=[dict(span=SPAN)])
        doc = dict(sentences=[row], state="detail")
        edit = dict(op="replace_range", doc=1, sentence=1, span=SPAN, units=PARTS)
        approve = dict(op="approve_details", doc=1)
        with self.assertRaisesRegex(ValueError, "Standalone digits"):
            self.submit(doc, dict(edit, register=[[len(WORD), len(NAME)]]), approve)
        saved, _ = self.submit(doc, edit, approve)
        self.assertEqual(saved["state"], "completed")
        self.assertEqual(saved["sentences"][0]["units"][1]["ruby"], ((0, 3, SOUND),))
        blank = dict(op="replace_units", doc=1, sentence=1, units=[PARTS[0], dict(PARTS[1], reading=None)])
        saved, _ = self.submit(saved, blank)
        digit = saved["sentences"][0]["units"][1]
        self.assertEqual((digit["reading"], digit["target"], digit["review"]), (None, False, []))
        saved, _ = self.submit(saved, dict(blank, units=PARTS))
        self.assertEqual(saved["sentences"][0]["units"][1]["reading"], SOUND)
        saved["sentences"].append(sentence(2, DIGITS, "ゼロゼロキュウ"))
        frequencies = published_reading_frequencies(self.bundle, dict(documents=[saved]), {1: saved})
        self.assertNotIn(DIGITS, frequencies)

    def test_standalone_digit_candidate_never_registers(self):
        row = sentence(1, DIGITS, SOUND)
        vote = candidate(row)
        saved, receipt = self.submit(dict(state="bulk", sentences=[row]), APPROVE, dictionary_review=vote)
        self.assertEqual(receipt["dictionary_entries"], [])
        self.assertNotIn("dictionary", saved["sentences"][0])

    def test_model_cannot_supply_digit_ruby_and_non_digit_formats_stay_ineligible(self):
        for surface in ("００９", "009", "０0９"):
            doc = dict(state="bulk", sentences=[sentence(1, surface, None)])
            mark = dict(op="mark_number", doc=1, sentence=1, span=[0, 3], prior=None)
            def answer(cases):
                return {key: dict(units=[dict(surface=surface, reading=SOUND)], note_ja="確認") for key in cases}
            saved, _ = self.submit(doc, mark, APPROVE, request=answer)
            self.assertEqual(saved["state"], "detail")
            self.assertIsNone(saved["sentences"][0]["units"][0]["reading"])
        for surface in ("1.5", "１，０００", "٠٠٩"):
            with self.assertRaises(ValueError):
                updated_unit(surface, SOUND, 0, lambda _: (), {})


if __name__ == "__main__":
    unittest.main()
