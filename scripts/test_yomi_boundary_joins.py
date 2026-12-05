import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from uuid import uuid4

from apply_yomi_review_issue import apply, store_boundary_joins, updated_unit
from bccwj_ruby import reviewed_alignment
from build_yomi_pages import build
from yomi_boundary_joins import approved_boundary_joins
from yomi_boundary_pilot import boundary_view
from yomi_lexicon import annotation_dictionary
from yomi_reading_pilot import attach_reading, prepare_rows, project_drafts, tentative_boundary
from yomi_segmentation import prepare_annotation, sudachi_b
from yomi_test_fixtures import prepare_fixed_annotation


class BoundaryJoinTest(unittest.TestCase):
    def test_review_choice_is_linked_and_only_the_join_is_saved(self):
        rows = []
        for sid, sentence in enumerate(("価格.comの安さ。", "価格.comには商品があります。"), 1):
            units = prepare_fixed_annotation(sentence)["units"]
            repair = dict(reason="all_matches_blocked", units=units, rounds=[dict(
                proposal={"before": ["価格", ".com"], "after": ["価格.com"]},
                blocked=[dict(span=[0, 6], reason="dictionary_supported_b_split")])])
            rows.append(dict(number=sid, text=sentence, status="boundary_review",
                             tentative_boundary=tentative_boundary(sentence, repair, None)))

        def mock_read(resolutions, docs, dictionary):
            readings = {"価格": "カカク", ".com": "ドットコム", "価格.com": "カカクコム",
                        "安": "ヤス", "商品": "ショウヒン"}
            return {(doc, sid): dict(number=sid, text=rows[sid - 1]["text"], status="draft",
                                    units=[updated_unit(surface, readings.get(surface), start, lambda _: (), {})
                                           for start, _, surface in units])
                    for (doc, sid), units in resolutions.items()}

        with TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "documents").mkdir()
            (root / "index.json").write_text(json.dumps(dict(documents=[dict(number=1, revision="r")])))
            (root / "documents/1.json").write_text(json.dumps(dict(number=1, state="bulk", sentences=rows)))
            for pair in ((False, False), (True, True), (True, False)):
                ops = [dict(op="resolve_boundary", doc=1, sentence=sid, rule="kakaku-com", join=join)
                       for sid, join in enumerate(pair, 1)]
                issue = dict(format="ja-yomi-review-issue-v1", submission=str(uuid4()), revisions={"1": "r"},
                             operations=[*ops, dict(op="approve_bulk", doc=1)])
                state = {}
                if pair[0] != pair[1]:
                    with self.assertRaisesRegex(ValueError, "linked choices disagree"):
                        apply(root, issue, {}, state, resolve_readings=mock_read)
                    continue
                _, docs = apply(root, issue, {}, state, resolve_readings=mock_read)
                self.assertTrue(all(s["units"][0]["surface"] == ("価格.com" if pair[0] else "価格")
                                    for s in docs[1]["sentences"]))
                path = root / "joins.json"
                path.write_text("[]")
                store_boundary_joins(path, state["submissions"][issue["submission"]]["boundary_joins"])
                self.assertEqual(approved_boundary_joins(path), ("kakaku-com",) if pair[0] else ())

    def test_join_review_publishes_ruby_and_resolves_without_another_reading_call(self):
        text = "価格.com。"
        tokenizer = annotation_dictionary().create()
        prepared = prepare_annotation(text, sudachi_b(reviewed=True))
        screening = dict(rows=[dict(number=1, text=text, api_view=boundary_view(prepared)[0],
                                     answer=dict(grammar="OK", boundary="REVIEW: 価格 .com"))])
        repair = dict(number=1, text=text, status="review", reason="all_matches_blocked",
                      units=prepared["units"], rounds=[dict(
                          proposal=dict(before=["価格", ".com"], after=["価格.com"]),
                          blocked=[dict(span=[0, 6], reason="dictionary_supported_b_split")])])
        rows = prepare_rows(screening, dict(rows=[repair]), dict(rows=[dict(number=1, text=text, skip=False)]),
                            tokenizer)
        self.assertEqual(rows[0]["status"], "draft")
        for unit in rows[0]["units"]:
            if "number" in unit:
                attach_reading(unit, {"価格": "カカク", ".com": "ドットコム"}[unit["surface"]])
        project_drafts(rows)

        with TemporaryDirectory() as temp:
            bundle = Path(temp) / "bundle"
            report = dict(rows=rows)
            build(report, report, dict(rows=[dict(number=1, text=text, status="ready_for_reading")]),
                  [dict(number=7, sentences=[1])], bundle)
            doc = json.loads((bundle / "documents/7.json").read_bytes())
            self.assertEqual(doc["sentences"][0]["status"], "boundary_review")
            self.assertEqual([(u["surface"], u["reading"]) for u in doc["sentences"][0]["units"][:2]],
                             [("価格", "カカク"), (".com", "ドットコム")])
            for join in (False, True):
                with self.subTest(join=join), patch("apply_yomi_review_issue.assign_prepared_rows") as api:
                    state = {}
                    submission = str(uuid4())
                    issue = dict(format="ja-yomi-review-issue-v1", submission=submission,
                                 revisions={"7": doc["revision"]}, operations=[
                                     dict(op="resolve_boundary", doc=7, sentence=1, rule="kakaku-com", join=join),
                                     dict(op="approve_bulk", doc=7)])
                    _, updated = apply(bundle, issue, {}, state)
                    line, = updated[7]["sentences"]
                    self.assertEqual(line["status"], "draft")
                    self.assertNotIn("tentative_boundary", line)
                    self.assertEqual(state["submissions"][submission]["boundary_joins"],
                                     ["kakaku-com"] if join else [])
                    if join:
                        self.assertEqual(line["units"][0]["reading"], "カカクドットコム")
                        self.assertEqual(line["units"][0]["ruby"], [[0, 2, "カカク"], [2, 6, "ドットコム"]])
                    else:
                        self.assertEqual(line["units"], doc["sentences"][0]["units"])
                    api.assert_not_called()

    def test_future_api_view_joins_only_the_approved_name(self):
        tokenize = sudachi_b(reviewed=True)
        with patch("yomi_segmentation.approved_boundary_joins", return_value=("kakaku-com",)):
            view = lambda text: boundary_view(prepare_annotation(text, tokenize))[0]
            self.assertIn("価格.com の", view("価格.comの安さ。"))
            for text in ("商品.comです。", "価格.com.cnです。", "価格.companyです。", "価格 .comです。", "新価格.comです。"):
                with self.subTest(text=text):
                    self.assertNotIn("価格.com", view(text))

    def test_joined_name_can_display_ruby_over_both_components(self):
        self.assertEqual(reviewed_alignment("価格.com", "カカクドットコム"), (
            (0, 2, "カカク"), (2, 6, "ドットコム")))


if __name__ == "__main__":
    unittest.main()
