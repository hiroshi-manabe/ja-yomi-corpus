"""Exercise occurrence-level dictionary joins through reading, Pages and issue intake."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from uuid import uuid4

from sudachipy import SplitMode

from apply_yomi_review_issue import apply, load, revision, store_dictionary_boundary_joins
from build_yomi_pages import build, refresh_document_candidate_joins
from yomi_api_cache import json_bytes
from yomi_boundary_joins import dictionary_join_index
from yomi_boundary_pilot import boundary_view
from yomi_lexicon import annotation_dictionary
from yomi_reading_pilot import attach_reading, prepare_rows, project_drafts
from yomi_segmentation import prepare_annotation


class DictionaryBoundaryReviewTests(unittest.TestCase):
    def test_linked_name_shares_proposal_across_layouts_without_losing_sources(self):
        def unit(start, surface, reading):
            target = surface != reading
            return dict(start=start, end=start + len(surface), surface=surface, reading=reading,
                        target=target, ruby=[[0, len(surface), reading]] if target else [],
                        review=[], changes=[], choices=[])

        def row(number, *units, **extra):
            return dict(number=number, text="ギャル曽根", status="draft", units=list(units), **extra)

        badge = dict(kind="candidate", surface="ギャル曽根", reading="ギャルソネ", span=[0, 5],
                     decision=dict(proposal=dict(lemma="ギャル曽根")))
        whole = unit(0, "ギャル曽根", "ギャルソネ")
        parts = [unit(0, "ギャル", "ギャル"), unit(3, "曽根", "ソネ")]
        note = dict(span=[0, 5], parts=[[0, 3, "ギャル"], [3, 5, "ソネ"]])
        searched = deepcopy(parts)
        searched[1]["web_evidence"] = dict(reading="ソネ", note_ja="検索結果")
        rows = [row(1, whole, dictionary=[badge]), row(2, *parts, known_names=[note]),
                row(3, deepcopy(whole)), row(4, *searched),
                row(5, parts[0], unit(3, "曽根", "ソネエ")), row(6, deepcopy(whole))]
        doc = dict(state="bulk", sentences=rows, repeated_expressions=[
            dict(surface="ギャル曽根", occurrences=[[n, 0, 5] for n in range(1, 6)])])
        self.assertEqual(refresh_document_candidate_joins(doc, linked_only=True), 3)
        for item in rows[:4]:
            self.assertEqual(item["dictionary"], [badge])
            self.assertEqual([u["surface"] for u in item["units"]], ["ギャル曽根"])
        self.assertEqual(rows[1]["units"][0]["split_suggestions"][0]["units"], parts)
        self.assertEqual(rows[1]["known_names"][0]["parts"], [[0, 5, "ギャルソネ"]])
        self.assertEqual(rows[3]["search_evidence"][0]["span"], [3, 5])
        self.assertEqual(rows[3]["search_evidence"][0]["match_reading"], "ギャルソネ")
        for item in rows[4:]:
            self.assertNotIn("dictionary", item)
        self.assertEqual(refresh_document_candidate_joins(doc), 0)

    def test_document_candidate_join_is_exact_and_can_restore_each_occurrence(self):
        def unit(surface, reading, ruby, start=0):
            return dict(start=start, end=start + len(surface), surface=surface, reading=reading,
                        ruby=ruby, target=True, choices=[], changes=[], review=[])

        def sentence(number, parts, badges=()):
            return dict(number=number, status="draft", text="".join(part["surface"] for part in parts),
                        units=parts, dictionary=list(badges))

        whole = unit("駅前", "エキマエ", [[0, 2, "エキマエ"]])
        badge = dict(kind="candidate", span=[0, 2], surface="駅前", reading="エキマエ",
                     decision=dict(reason="駅の前", proposal=dict(lemma="駅前", reading="エキマエ",
                                   pos=["名詞", "普通名詞", "一般", "*", "*", "*"])))
        parts = [unit("駅", "エキ", [[0, 1, "エキ"]]), unit("前", "マエ", [[0, 1, "マエ"]], 1)]
        mismatch = [parts[0], unit("前", "ゼン", [[0, 1, "ゼン"]], 1)]
        doc = dict(number=1, state="bulk", split_readings={}, sentences=[
            sentence(1, [whole], [badge]), sentence(2, list(parts)), sentence(3, list(parts)),
            sentence(4, mismatch)])
        self.assertEqual(refresh_document_candidate_joins(doc), 2)
        for row in doc["sentences"][1:3]:
            self.assertEqual(row["dictionary"], [badge])
            joined, = row["units"]
            self.assertEqual(joined["reading"], whole["reading"])
            self.assertEqual(joined["split_suggestions"][0]["units"], parts)
        self.assertEqual(doc["sentences"][3]["units"], mismatch)
        self.assertEqual(refresh_document_candidate_joins(doc), 0)

        with TemporaryDirectory() as directory:
            bundle = Path(directory)
            (bundle / "documents").mkdir()
            revision(doc)
            (bundle / "documents/1.json").write_bytes(json_bytes(doc))
            (bundle / "index.json").write_bytes(json_bytes(dict(documents=[
                dict(number=1, revision=doc["revision"], state="bulk", count=4)])))
            issue = dict(format="ja-yomi-review-issue-v1", submission=str(uuid4()),
                         revisions={"1": doc["revision"]}, operations=[
                             dict(op="split_reading", doc=1, sentence=2, span=[0, 2], choice=0),
                             dict(op="approve_bulk", doc=1)])
            _, docs = apply(bundle, issue, {}, {})
            restored = docs[1]["sentences"][1]
            self.assertEqual(restored["units"], parts)
            self.assertFalse(restored.get("dictionary"))
            self.assertEqual(docs[1]["sentences"][2]["dictionary"], [badge])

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
