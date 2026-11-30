"""Exercise occurrence-level dictionary joins through reading, Pages and issue intake."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from uuid import uuid4

from sudachipy import SplitMode

from apply_yomi_review_issue import apply, load, store_dictionary_boundary_joins
from build_yomi_pages import build
from yomi_boundary_joins import dictionary_join_index
from yomi_boundary_pilot import boundary_view
from yomi_lexicon import annotation_dictionary
from yomi_reading_pilot import attach_reading, prepare_rows, project_drafts
from yomi_segmentation import prepare_annotation


class DictionaryBoundaryReviewTests(unittest.TestCase):
    def test_one_approved_occurrence_trains_the_exact_future_join(self):
        text = "人見知りと人見知りです。"
        tokenizer = annotation_dictionary().create()
        tokenize = lambda text: tokenizer.tokenize(text, SplitMode.B)
        with patch("yomi_boundary_joins.dictionary_join_index", return_value={}):
            prepared = prepare_annotation(text, tokenize)
        screening = dict(rows=[dict(number=1, text=text, api_view=boundary_view(prepared)[0],
                                    answer={"grammar": "OK", "boundary": "REVIEW: 人 見知り"})])
        spans = [[0, 4], [5, 9]]
        correction = dict(rows=[dict(number=1, text=text, status="review", units=prepared["units"],
                                     reason="all_matches_blocked", rounds=[
            dict(proposal=dict(before=["人", "見知り"], after=["人見知り"]),
                 target=dict(quote="人 見知り", spans=spans),
                 blocked=[dict(span=span, reason="dictionary_supported_b_split") for span in spans])
        ])])
        intake = dict(rows=[dict(number=1, text=text, skip=False)])
        with patch("yomi_boundary_joins.dictionary_join_index", return_value={}):
            row, = prepare_rows(screening, correction, intake, tokenizer)
        self.assertEqual(row["status"], "draft")
        self.assertNotIn("tentative_boundary", row)
        self.assertEqual([item["cut"] for item in row["dictionary_joins"]], [1, 6])
        for unit in row["units"]:
            if "number" in unit:
                attach_reading(unit, {"人": "ヒト", "見知り": "ミシリ"}[unit["surface"]])
        project_drafts([row])
        report = dict(rows=[row])
        with TemporaryDirectory() as directory:
            root = Path(directory)
            bundle = root / "pages"
            build(report, report, dict(rows=[dict(number=1, text=text, status="ready_for_reading")]),
                  [dict(number=1, sentences=[1])], bundle)
            doc = load(bundle / "documents/1.json")
            issue = dict(format="ja-yomi-review-issue-v1", submission=str(uuid4()), revisions={"1": doc["revision"]},
                         operations=[dict(op="join_dictionary_boundaries", doc=1, sentence=1, cuts=[1]),
                                     dict(op="approve_bulk", doc=1)])
            state = {}
            _, docs = apply(bundle, issue, {}, state)
            updated, = docs[1]["sentences"]
            self.assertEqual([unit["surface"] for unit in updated["units"]],
                             ["人見知り", "と", "人", "見知り", "です", "。"])
            self.assertEqual(updated["units"][0]["reading"], "ヒトミシリ")
            self.assertEqual(updated["units"][0]["ruby"], [[0, 1, "ヒト"], [1, 3, "ミシ"]])
            self.assertEqual([item["cut"] for item in updated["dictionary_joins"]], [6])
            registration = state["submissions"][issue["submission"]]["dictionary_boundary_joins"]
            path = root / "rules.json"
            store_dictionary_boundary_joins(path, registration)
            store_dictionary_boundary_joins(path, registration)
            rule, = load(path)
            with patch("yomi_boundary_joins.dictionary_join_index", return_value=dictionary_join_index(path)):
                next_units = prepare_annotation(text, tokenize)["units"]
            self.assertEqual([unit[2] for unit in next_units], ["人見知り", "と", "人見知り", "です", "。"])
            different = deepcopy(rule)
            different["tokens"][0][1] = "ジン"
            with patch("yomi_boundary_joins.dictionary_join_index", return_value={"人": [different]}):
                self.assertEqual(prepare_annotation(text, tokenize)["units"], prepared["units"])
