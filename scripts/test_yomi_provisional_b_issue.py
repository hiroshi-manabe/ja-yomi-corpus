"""First-use B decisions must come from the exact revision the reviewer approved."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from uuid import uuid4

from sudachipy import Dictionary

from apply_yomi_review_issue import apply, provisional_b_reviews, updated_unit
from build_yomi_pages import refresh_provisional_b
from yomi_api_cache import json_bytes
from yomi_b_candidates import b_decisions, b_key

PAIR = ("一石二鳥", "イッセキニチョウ")
PARTS = [["一", "イッ"], ["石", "セキ"], ["二", "ニ"], ["鳥", "チョウ"]]
APPROVE = dict(op="approve_bulk", doc=1)
SPLIT = dict(op="split_reading", doc=1, sentence=5, span=[0, 4], choice=0)


def document(number, pair=PAIR):
    unit = updated_unit(*pair, 0, lambda _: (), {}, override=True)
    unit["provisional_b"] = True
    row = dict(number=5, status="draft", text=pair[0], units=[unit])
    return dict(number=number, revision="old", state="bulk", split_readings={}, sentences=[row])


def issue(*operations):
    return dict(format="ja-yomi-review-issue-v1", submission=str(uuid4()), revisions={"1": "old"},
                operations=list(operations))


def layout(doc):
    return [[u["surface"], u["reading"]] for u in doc["sentences"][0]["units"]]


class ProvisionalBIssueTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dictionary = Dictionary(dict="core")

    def setUp(self):
        self.bundle = Path(self.enterContext(TemporaryDirectory()))
        (self.bundle / "documents").mkdir()
        self.enterContext(patch("apply_yomi_review_issue.annotation_dictionary", return_value=self.dictionary))

    def publish(self, *docs):
        seen, index = set(), []
        for doc in docs:
            refresh_provisional_b(doc, seen, {})
            number = doc["number"]
            index.append(dict(number=number, revision=doc["revision"], state=doc["state"]))
            (self.bundle / f"documents/{number}.json").write_bytes(json_bytes(doc))
        (self.bundle / "index.json").write_bytes(json_bytes(dict(documents=index)))

    def test_approval_records_whole_partial_or_all_and_updates_only_pending_occurrences(self):
        pending = document(2)
        evidence = dict(reading=PAIR[1], note_ja="確認済み", sources=[])
        pending["sentences"][0]["units"][0]["web_evidence"] = evidence
        self.publish(document(1), pending, dict(document(3), state="completed"))
        for operations, expected in (
            ([APPROVE], [list(PAIR)]),
            ([dict(SPLIT, cuts=[1, 3]), APPROVE], [PARTS[0], ["石二", "セキニ"], PARTS[-1]]),
            ([SPLIT, APPROVE], PARTS),
        ):
            with self.subTest(operations=operations):
                submission, state = issue(*operations), {}
                index, docs = apply(self.bundle, submission, {}, state, defer_dictionary=True)
                self.assertEqual(b_decisions(state), {b_key(*PAIR): expected})
                self.assertEqual(state["submissions"][submission["submission"]]["provisional_b_decisions"],
                                 b_decisions(state))
                self.assertEqual(docs.keys(), {1, 2})
                for number, doc in docs.items():
                    self.assertEqual(layout(doc), expected)
                    self.assertFalse(provisional_b_reviews(doc["sentences"][0]))
                    self.assertEqual(index["documents"][number - 1]["revision"], doc["revision"])
                if len(expected) > 1:
                    self.assertEqual(docs[2]["sentences"][0]["search_evidence"], [dict(evidence, span=[0, 4])])
                self.assertIsNone(apply(self.bundle, submission, {}, state))

    def test_skip_exclusion_escalation_or_other_reading_moves_review_forward(self):
        first = document(1)
        first["sentences"][0]["units"][0]["choices"].append(dict(reading="ベツ", ruby=[[0, 4, "ベツ"]]))
        self.publish(first, document(2))
        edit = dict(doc=1, sentence=5, span=[0, 4], prior=PAIR[1])

        def unchanged(cases):
            return {key: dict(note_ja="確認", units=case["prior_units"]) for key, case in cases.items()}

        for op in (dict(op="skip", doc=1), dict(op="skip", doc=1, sentence=5),
                   dict(op="exclude", doc=1), dict(op="exclude", doc=1, sentence=5),
                   dict(op="clear", **edit), dict(op="reading", **edit, reading="ベツ")):
            with self.subTest(op=op):
                state = {}
                _, docs = apply(self.bundle, issue(op, APPROVE), {}, state, request=unchanged)
                self.assertFalse(b_decisions(state))
                self.assertTrue(provisional_b_reviews(docs[2]["sentences"][0]))

    def test_unmarked_duplicate_or_changed_component_does_not_decide(self):
        first = document(1)
        self.publish(document(2), first)
        state = {}
        apply(self.bundle, issue(APPROVE), {}, state)
        self.assertFalse(b_decisions(state))
        self.publish(document(1))
        change = dict(op="reading", doc=1, sentence=5, span=[0, 1], prior="イッ", reading=None)
        apply(self.bundle, issue(SPLIT, change, APPROVE), {}, state)
        self.assertFalse(b_decisions(state))

    def test_conflicts_and_unapproved_splits_leave_decisions_unchanged(self):
        self.publish(document(1))
        state = {"provisional_b_decisions": {b_key(*PAIR): PARTS}}
        with self.assertRaisesRegex(ValueError, "Conflicting provisional B"):
            apply(self.bundle, issue(APPROVE), {}, state)
        self.assertEqual(b_decisions(state), {b_key(*PAIR): PARTS})
        with self.assertRaisesRegex(ValueError, "bulk approval"):
            apply(self.bundle, issue(SPLIT), {}, {})

    def test_inflected_decision_updates_matching_lemma(self):
        self.publish(document(1, ("相手取っ", "アイテドッ")), document(2, ("相手取る", "アイテドル")))
        state = {}
        _, docs = apply(self.bundle, issue(SPLIT, APPROVE), {}, state)
        self.assertEqual(layout(docs[1]), [["相手", "アイテ"], ["取っ", "ドッ"]])
        self.assertEqual(layout(docs[2]), [["相手", "アイテ"], ["取る", "ドル"]])
        self.assertEqual(b_decisions(state), {"相手取る\tアイテドル": layout(docs[2])})

    def test_symbol_parts_keep_dictionary_readings_and_respect_standalone_zero(self):
        for pair, expected in ((("〇×", "マルバツ"), [["〇", "マル"], ["×", "バツ"]]),
                               (("Ａ４", "エーヨン"), [["Ａ", "エー"], ["４", "ヨン"]]),
                               (("＋α", "プラスアルファ"), [["＋", "プラス"], ["α", "アルファ"]])):
            with self.subTest(pair=pair):
                self.publish(document(1, pair), document(2, pair))
                state = {}
                _, docs = apply(self.bundle, issue(dict(SPLIT, span=[0, 2]), APPROVE), {}, state)
                self.assertEqual(b_decisions(state), {b_key(*pair): expected})
                self.assertEqual(layout(docs[1]), layout(docs[2]))
                if pair[0].startswith("〇"):
                    self.assertIsNone(layout(docs[1])[0][1])
                if pair[0].endswith("４"):
                    self.assertIsNone(layout(docs[1])[1][1])


if __name__ == "__main__":
    unittest.main()
