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
PARTIAL = [["一石", "イッセキ"], ["二鳥", "ニチョウ"]]
WHOLE = [list(PAIR)]
APPROVE = dict(op="approve_bulk", doc=1)
SPLIT = dict(op="split_reading", doc=1, sentence=5, span=[0, 4], choice=0)


def document(number, pair=PAIR):
    unit = updated_unit(*pair, 0, lambda _: (), {}, override=True)
    unit["provisional_b"] = True
    row = dict(number=5, status="draft", text=pair[0], units=[unit])
    return dict(number=number, revision="old", state="bulk", split_readings={}, sentences=[row])


def issue(*operations):
    return dict(format="ja-yomi-review-issue-v1", submission=str(uuid4()),
                revisions={str(op["doc"]): "old" for op in operations},
                operations=list(operations))


def repeated_document(number=1, count=2):
    doc = document(number)
    for i in range(1, count):
        doc["sentences"].append(dict(document(number)["sentences"][0], number=5+i))
    return doc


def grouped(parts, sentence=5, *, individual=False, doc=1, pair=PAIR):
    return dict(op="replace_range", doc=doc, sentence=sentence, span=[0, len(pair[0])],
                provisional_b=list(pair), individual=individual,
                units=[dict(surface=s, reading=r) for s, r in parts])


def layouts(doc):
    return [[[u["surface"], u["reading"]] for u in row.get("units", ())] for row in doc["sentences"]]


def layout(doc):
    return layouts(doc)[0]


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

    def test_partial_split_reaches_untouched_approved_peers_and_preserves_evidence(self):
        first = repeated_document()
        row = first["sentences"][0]
        evidence = dict(reading=PAIR[1], note_ja="確認済み", sources=[])
        row["text"] *= 3
        row["units"].extend([dict(row["units"][0], start=4, end=8, web_evidence=evidence),
                             dict(row["units"][0], start=8, end=12, provisional_b=False)])
        self.publish(first, document(2), document(3), dict(document(4), state="completed"))
        state = {}
        _, docs = apply(self.bundle, issue(dict(APPROVE, doc=2), dict(SPLIT, cuts=[2]), APPROVE), {}, state)
        self.assertEqual(docs.keys(), {1, 2, 3})
        self.assertEqual(layouts(docs[1]), [PARTIAL * 2 + WHOLE, PARTIAL])
        self.assertEqual(docs[1]["sentences"][0]["search_evidence"], [dict(evidence, span=[4, 8])])
        self.assertEqual(layout(docs[2]), PARTIAL)
        self.assertEqual(layout(docs[3]), PARTIAL)
        self.assertEqual(docs[2]["state"], "completed")

    def test_detached_whole_and_split_do_not_change_shared_decision_or_memory(self):
        self.publish(repeated_document(count=3), document(2), document(3))
        for first, second, expected in ((PARTIAL, WHOLE, PARTIAL), (WHOLE, PARTS, WHOLE)):
            with self.subTest(first=first):
                state = {"boundary_history": {}}
                submission = issue(grouped(first), grouped(second, 6, individual=True),
                                   grouped(second, doc=2, individual=True), APPROVE, dict(APPROVE, doc=2))
                _, docs = apply(self.bundle, submission, {}, state)
                self.assertEqual(layouts(docs[1]), [first, second, expected])
                self.assertEqual(layout(docs[2]), second)
                self.assertEqual(layout(docs[3]), expected)
                self.assertEqual(b_decisions(state), {b_key(*PAIR): expected})
                self.assertFalse({"1:6:0:4", "2:5:0:4"} & state["boundary_history"].keys())

    def test_only_explicit_detachment_can_pass_first_use_to_a_peer_in_that_document(self):
        self.publish(repeated_document(), document(2), document(3))
        for operations, expected in [
                ([grouped(PARTS, individual=True)], WHOLE),
                ([grouped(WHOLE, individual=True), grouped(PARTIAL, 6)], PARTIAL),
                ([grouped(PARTS, individual=True), grouped(WHOLE, 6, individual=True)], None),
                ([dict(op="skip", doc=1, sentence=5), grouped(PARTIAL, 6)], None),
                ([dict(op="exclude", doc=1, sentence=5), grouped(PARTIAL, 6)], None)]:
            with self.subTest(ops=operations):
                state = {}
                _, docs = apply(self.bundle, issue(*operations, APPROVE, dict(APPROVE, doc=2)), {}, state)
                self.assertEqual(b_decisions(state).get(b_key(*PAIR)), expected)
                self.assertEqual(layout(docs[2]), expected or WHOLE)
                self.assertEqual(bool(provisional_b_reviews(docs[3]["sentences"][0])), not expected)

    def test_unoffered_group_edit_is_local_and_never_confirms(self):
        self.publish(document(2), document(1))
        state = {}
        _, docs = apply(self.bundle, issue(grouped(PARTIAL), APPROVE), {}, state)
        self.assertEqual(layout(docs[1]), PARTIAL)
        self.assertFalse(b_decisions(state))

    def test_conflicting_linked_edits_and_superseded_first_use(self):
        self.publish(repeated_document(), document(2))
        for op in (SPLIT, grouped(PARTS)):
            with self.subTest(op=op), self.assertRaisesRegex(ValueError, "Conflicting linked"):
                apply(self.bundle, issue(op, grouped(PARTIAL, 6), APPROVE), {}, {})
        state = {}
        change = dict(op="reading", doc=1, sentence=5, span=[0, 1], prior="イッ", reading=None)
        _, docs = apply(self.bundle, issue(grouped(PARTS), grouped(PARTS, 6), change, APPROVE), {}, state)
        self.assertFalse(b_decisions(state))
        self.assertIsNone(layout(docs[1])[0][1])
        self.assertTrue(provisional_b_reviews(docs[2]["sentences"][0]))

    def test_detached_whole_does_not_vote_for_dictionary_registration(self):
        first = document(1)
        first["sentences"][0]["dictionary"] = [
            dict(kind="candidate", span=[0, 4], surface=PAIR[0], reading=PAIR[1],
                 decision=dict(proposal=dict(lemma=PAIR[0], reading=PAIR[1])))]
        self.publish(first, document(2))
        state = {}
        _, docs = apply(self.bundle, issue(grouped(WHOLE, individual=True), APPROVE), {}, state)
        self.assertNotIn("dictionary_vote_history", state)
        self.assertNotIn("dictionary", docs[1]["sentences"][0])
        self.assertFalse(b_decisions(state))

    def test_changed_or_escalated_peer_is_never_overwritten(self):
        first = repeated_document()
        first["sentences"][1]["units"][0]["choices"].append(dict(reading="ベツ", ruby=[[0, 4, "ベツ"]]))
        self.publish(first)
        edit = dict(doc=1, sentence=6, span=[0, 4], prior=PAIR[1])

        def unchanged(cases):
            return {key: dict(note_ja="確認", units=case["prior_units"]) for key, case in cases.items()}

        for op in (dict(op="clear", **edit), dict(op="reading", **edit, reading="ベツ")):
            with self.subTest(op=op):
                _, docs = apply(self.bundle, issue(SPLIT, op, APPROVE), {}, {}, request=unchanged)
                self.assertEqual(layouts(docs[1]), [PARTS, [[PAIR[0], op.get("reading", PAIR[1])]]])

    def test_invalid_grouped_operations_are_rejected(self):
        first = repeated_document()
        first["sentences"][1]["units"][0].pop("provisional_b")
        self.publish(first)
        valid = grouped(PARTIAL)
        for op in (dict(valid, group=PAIR[0]), dict(valid, register=[[0, 2]]), dict(valid, individual=1),
                   dict(valid, provisional_b=[PAIR[0], "ベツ"]), dict(valid, span=[0, 3]),
                   dict(valid, sentence=6), grouped([["一石", "イッ"], ["二鳥", "セキニチョウ"]])):
            with self.subTest(op=op), self.assertRaises(ValueError):
                apply(self.bundle, issue(op, APPROVE), {}, {})
        with self.assertRaisesRegex(ValueError, "bulk approval"):
            apply(self.bundle, issue(valid), {}, {})
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            apply(self.bundle, issue(valid, valid, APPROVE), {}, {})
        pair = ("一価関数", "イッカカンスウ")
        self.publish(document(1, pair))
        invalid = grouped([["一価関", "イッカカン"], ["数", "スウ"]], pair=pair)
        with self.assertRaisesRegex(ValueError, "offsets"):
            apply(self.bundle, issue(invalid, APPROVE), {}, {})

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

    def test_digit_readings_are_per_span_even_with_a_shared_b_decision(self):
        pair = ("５W1H", "ゴダブリューイチエイチ")
        canonical = [["５", "ゴ"], ["Ｗ", "ダブリュー"], ["１", "イチ"], ["Ｈ", "エイチ"]]
        parts = [[s, kana] for s, (_, kana) in zip(pair[0], canonical)]
        blank = [["５", None], parts[1], ["1", None], parts[3]]
        self.publish(document(1, pair), document(2, pair))
        for split in (SPLIT, grouped(parts, pair=pair), grouped(blank, pair=pair)):
            for selected in ((), (0,), (2,), (0, 2)):
                with self.subTest(split=split, selected=selected):
                    ops = [dict(op="reading", doc=1, sentence=5, span=[i, i+1], prior=None, reading=parts[i][1])
                           for i in selected]
                    state = {}
                    _, docs = apply(self.bundle, issue(split, *ops, APPROVE), {}, state)
                    self.assertEqual(b_decisions(state), {b_key(*pair): canonical})
                    self.assertEqual(layout(docs[2]), blank)
                    self.assertEqual(layout(docs[1]), [parts[i] if i in selected else blank[i] for i in range(4)])
                    for i in selected:
                        digit = docs[1]["sentences"][0]["units"][i]
                        self.assertEqual(digit["ruby"], ((0, 1, parts[i][1]),))
                        self.assertEqual([c["reading"] for c in digit["choices"]], [parts[i][1], None])

    def test_provisional_digit_choice_requires_an_exact_displayed_span_and_sound(self):
        pair = ("５W1H", "ゴダブリューイチエイチ")
        self.publish(document(1, pair))
        pick = dict(op="reading", doc=1, sentence=5, span=[2, 3], prior=None, reading="イチ")
        for ops in ((pick, SPLIT), (dict(SPLIT, cuts=[1]), pick), (SPLIT, dict(pick, span=[0, 1])),
                    (SPLIT, dict(pick, span=[2.0, 3])),
                    (SPLIT, dict(pick, reading="ワン")), (SPLIT, dict(pick, prior="イチ"))):
            with self.subTest(ops=ops), self.assertRaises(ValueError):
                apply(self.bundle, issue(*ops, APPROVE), {}, {})

        def review(cases):
            case, = cases.values()
            self.assertEqual(case["prior_units"], [dict(surface="1", reading=None)])
            return {key: dict(units=case["prior_units"], note_ja="確認") for key in cases}

        state = {}
        _, docs = apply(self.bundle, issue(SPLIT, dict(pick, op="clear", reading=None), APPROVE), {}, state,
                        request=review)
        self.assertFalse(b_decisions(state))
        self.assertEqual(docs[1]["state"], "detail")
        self.assertEqual(docs[1]["sentences"][0]["detail"][0]["span"], [2, 3])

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
