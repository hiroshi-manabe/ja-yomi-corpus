from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from uuid import uuid4
from unittest.mock import patch

from sudachipy import SplitMode

from apply_yomi_review_issue import (StaleReviewIssue, preserves_split_reading, apply, apply_learned_boundary_defaults, public_receipt, refresh_queued_registrations,
                                     request_reviews, store_registrations, updated_unit, write_bundle)
from bccwj_ruby import dictionary_readings
from build_yomi_pages import (prepare_digit_splits, quiet_connective_spans, FIRST_DICTIONARY_USE, FIRST_RENDAKU_REVIEW, build, dictionary_boundary_matches, dictionary_candidate_splits,
                              missing_kana_number_split, refresh_missing_kana_number_splits, refresh_contextual_boundary_choices, refresh_kaomoji,
                              FIRST_KANJI_COUNTER_REVIEW, mark_first_dictionary_uses, mark_first_kanji_counter_reviews,
                              mark_first_rendaku_reviews, add_api_merge_splits, reading_split_suggestions, add_dictionary_decompositions, processed_name_spans,
                              record_unconfirmed_reading_searches, refresh_dictionary_boundary_matches, refresh_reading_requirements,
                              refresh_review_reading_choices, registered_usage_badges)
from yomi_kana_boundary import run as resolve_kana_boundaries
from yomi_annotation_pipeline import run as annotate
from yomi_boundary_memory import remembered_layouts
from yomi_boundary_pilot import boundary_view
from yomi_dictionary_reading_cues import reading_omission_cues
from yomi_lexicon import annotation_dictionary
from yomi_reading_pilot import attach_reading, prepare_rows, project_drafts, reading_view, sudachi_baseline_metadata
from yomi_reading_review import run
from yomi_segmentation import prepare_annotation, sudachi_b
from yomi_source_skips import KANGXI_RADICAL, KANGXI_SKIP_NOTE, mark_kangxi_radical_skips
from yomi_test_fixtures import prepare_fixed_annotation


class PagesExclusionTests(unittest.TestCase):
    def test_counter_ko_ruby_survives_annotation_and_review(self):
        for counter in ("ケ", "ヶ"):
            unit = dict(surface=counter + "口", span=(11, 13), number="1", method="api")
            attach_reading(unit, "コグチ")
            row = dict(status="draft", units=[unit])
            project_drafts([row])
            self.assertEqual(unit["review"], [])
            self.assertEqual(row["ruby"], [dict(span=(11, 12), reading="コ"),
                                           dict(span=(12, 13), reading="グチ")])
            for surface, reading, bases in ((counter + "口", "コグチ", ((0, 1, "コ"), (1, 2, "グチ"))),
                                            (counter, "コ", ((0, 1, "コ"),))):
                saved = updated_unit(surface, reading, 11, lambda _: (), {})
                self.assertTrue(saved["target"])
                self.assertEqual(saved["ruby"], bases)
                self.assertEqual(saved["choices"][0]["ruby"], bases)
            self.assertFalse(updated_unit(counter, None, 11, lambda _: (), {})["target"])
        unit = dict(surface="け口")
        attach_reading(unit, "コグチ")
        self.assertIn("visible_kana_mismatch", unit["review"])

    def test_kaomoji_refresh_corrects_labels_and_restorable_gestures(self):
        def row(words):
            text, units = "", []
            for surface, reading in words:
                units.append(dict(start=len(text), end=len(text) + len(surface), surface=surface,
                                  reading=reading, target=False))
                text += surface
            return dict(text=text, units=units)

        labels = row([("＜", None), ("入門", "ニュウモン"), ("＞＜", "カオモジ"), ("応用", "オウヨウ"),
                      ("＞＜", "カオモジ"), ("プロ", "プロ"), ("＞", None), ("。", None), ("＞＜", "カオモジ")])
        gesture = row([("も", "モ"), ("f", "エフ"), ("(-_-;)", "カオモジ"), ("。", None)])
        spans = [[u["start"], u["end"], u["surface"]] for u in gesture["units"]]
        gesture["tentative_boundary"] = dict(units=spans)
        doc = dict(sentences=[labels, dict(text=gesture.pop("text"), restorable=gesture)])
        self.assertTrue(refresh_kaomoji(doc))
        self.assertFalse(refresh_kaomoji(doc))
        self.assertEqual([(u["surface"], u["reading"]) for u in labels["units"]],
                         [("＜", None), ("入門", "ニュウモン"), ("＞", None), ("＜", None), ("応用", "オウヨウ"),
                          ("＞", None), ("＜", None), ("プロ", "プロ"), ("＞", None), ("。", None), ("＞＜", "カオモジ")])
        self.assertEqual([u["surface"] for u in gesture["units"]], ["も", "f(-_-;)", "。"])
        self.assertEqual(gesture["units"][1]["reading"], "カオモジ")
        self.assertEqual(spans, [[0, 1, "も"], [1, 8, "f(-_-;)"], [8, 9, "。"]])

    def test_latin_readings_cross_case_and_width_without_replacing_current(self):
        from apply_yomi_review_issue import latin_choice_refresh
        def unit(surface):
            return dict(surface=surface, target=True, reading="ダブルハイ",
                        choices=[dict(reading="ダブルハイ", ruby=[]), dict(reading=None, ruby=[])])
        variants = [unit(w) for w in ("W杯", "Ｗ杯", "w杯", "ｗ杯")]
        refresh = latin_choice_refresh({"W杯": {"ダブリューハイ": 1}, "ｗ杯": {"ワールドカップ": 5}},
                                       lambda w: ("ワールドカップ",) if w == "w杯" else ())
        doc = dict(sentences=[dict(restorable=dict(units=variants))])
        self.assertTrue(refresh(doc))
        self.assertFalse(refresh(doc))
        for u in variants:
            choices = [c["reading"] for c in u["choices"]]
            self.assertEqual(choices[0], u["reading"])
            self.assertEqual(choices[1], "ダブリューハイ" if u["surface"] == "W杯" else "ワールドカップ")
            self.assertEqual(set(choices), {"ダブルハイ", "ダブリューハイ", "ワールドカップ", None})
            self.assertIsNone(choices[-1])
        w = unit("Ｗ杯")
        latin_choice_refresh({}, lambda s: ("ワールドカップ",) if s == "w杯" else ())(
            dict(sentences=[dict(units=[w])]))
        self.assertEqual(w["choices"][1]["ruby"], [[0, 2, "ワールドカップ"]])

    def test_edited_symbol_ruby_and_date_requirements(self):
        for glyph, reading in (("㍿", "カブシキガイシャ"), ("㈱", "カブ"), ("㊐", "ニチ"), ("〼", "マス")):
            unit = updated_unit(glyph, reading, 0, lambda _: (), {})
            self.assertTrue(unit["target"])
            self.assertEqual(unit["ruby"], ((0, 1, reading),))
        date = updated_unit("㊐", None, 3, lambda _: (), {})
        brand = updated_unit("㊍", None, 2, lambda _: (), {})
        doc = dict(sentences=[dict(text="4/3㊐", units=[date]), dict(text="DE㊍RU", units=[brand])])
        self.assertTrue(refresh_reading_requirements(doc))
        self.assertEqual(date["review"], ["missing_required_ruby"])
        self.assertFalse(brand["target"])

    def test_seven_colors_has_an_independent_quantity_layout(self):
        row = dict(number=1, text="七色", status="draft", units=[
            dict(surface="七色", reading="ナナイロ", start=0, end=2)])
        doc = dict(state="bulk", sentences=[row])
        self.assertTrue(refresh_contextual_boundary_choices(doc, lambda s: ("イロ",), lambda s: s == "色"))
        parts = row["learned_boundaries"][0]["alternatives"][0]
        self.assertEqual([p["reading"] for p in parts], ["ナナ", "ショク"])
        self.assertEqual(row["units"][0]["reading"], "ナナイロ")

    def test_portion_and_lexical_ichininmae_are_locally_interchangeable(self):
        layouts = {"一人前", "一/人前", "一人/前", "一/人/前"}
        for layout in layouts:
            units = []
            start = 0
            for word in layout.split("/"):
                kana = "".join(("イチ", "ニン", "マエ")[start:start + len(word)])
                units.append(updated_unit(word, kana, start, lambda _: (), {}))
                start += len(word)
            row = dict(text="一人前", units=units, number=1, status="draft")
            doc = dict(state="bulk", sentences=[row])
            self.assertTrue(refresh_contextual_boundary_choices(doc, lambda _: ()))
            choice, = row["learned_boundaries"]
            self.assertEqual({"/".join(p["surface"] for p in alt) for alt in choice["alternatives"]},
                             layouts - {layout})
            for alt in choice["alternatives"]:
                self.assertEqual("".join(p["reading"] for p in alt), "イチニンマエ")

    def test_partial_split_does_not_merge_existing_parts(self):
        dictionary = annotation_dictionary()
        joined = [("のような", "ノヨウナ")]
        split = [("の", "ノ"), ("ような", "ヨウナ")]
        finer = [("の", "ノ"), ("よう", "ヨウ"), ("な", "ナ")]
        history = remembered_layouts({"1": dict(before=joined, after=split)})
        rows = []
        for number, parts in enumerate((joined, split, finer), 1):
            units = []
            for s, k in parts:
                units.append(updated_unit(s, k, units[-1]["end"] if units else 0, lambda _: (), {}))
            rows.append(dict(status="draft", number=number, text="のような", units=units))
        reports = apply_learned_boundary_defaults(dict(state="bulk", sentences=rows), history, dictionary, lambda _: ())
        self.assertEqual([r["sentence"] for r in reports], [1])
        self.assertEqual([[(u["surface"], u["reading"]) for u in row["units"]] for row in rows],
                         [split, split, finer])

    def test_context_sensitive_kana_controls_keep_only_plausible_cuts(self):
        for word, kana, cut in (("すると", "スルト", 2), ("どうして", "ドウシテ", 2), ("たかが", "タカガ", 2)):
            history = {"1": dict(before=[(word, kana)], after=[(word[:cut], kana[:cut]), (word[cut:], kana[cut:])])}
            self.assertFalse(remembered_layouts(history))
            row = dict(status="draft", number=1, text=word + "、続く", units=[updated_unit(word, kana, 0, lambda _: (), {})])
            self.assertTrue(refresh_contextual_boundary_choices(dict(state="bulk", sentences=[row]), lambda _: ()))
            choice, = row["learned_boundaries"]
            self.assertTrue(choice["contextual"])
            self.assertEqual(choice["span"], [0, len(word)])
            self.assertEqual([p["surface"] for p in choice["alternatives"][0]], [word[:cut], word[cut:]])
            self.assertTrue(all(not p["ruby"] for layout in choice["alternatives"] for p in layout))

    def test_connective_edits_are_local_in_both_directions(self):
        for last, kana in (("で", "デ"), ("に", "ニ")):
            split = [("の", "ノ"), (last, kana)]
            joined = [("の" + last, "ノ" + kana)]
            for current, alternate in ((joined, split), (split, joined)):
                self.assertFalse(remembered_layouts({"1": dict(before=alternate, after=current)}))
                units = [updated_unit(s, k, i, lambda _: (), {}) for i, (s, k) in enumerate(current)]
                row = dict(status="draft", number=1, text="の" + last, units=units)
                doc = dict(state="bulk", sentences=[row])
                self.assertFalse(refresh_contextual_boundary_choices(doc, lambda _: ()))
                self.assertNotIn("learned_boundaries", row)
                for contextual in (True, False):
                    row["learned_boundaries"] = [dict(span=[0, 2], contextual=contextual)]
                    self.assertTrue(refresh_contextual_boundary_choices(doc, lambda _: ()))
                    self.assertNotIn("learned_boundaries", row)
                self.assertEqual([(u["surface"], u["reading"]) for u in units], current)
            text = "もの" + last
            self.assertEqual(quiet_connective_spans(text, {(1, 3)}, {(1, 2), (2, 3)}), {(1, 2), (2, 3)})
            self.assertEqual(quiet_connective_spans(text, {(1, 2), (2, 3)}, {(1, 3)}), {(1, 3)})
            self.assertFalse(quiet_connective_spans(text, {(0, 2), (2, 3)}, {(1, 3)}))
            self.assertFalse(quiet_connective_spans(text, {(1, 3)}, {(0, 2), (2, 3)}))

    def test_contextual_numbers_keep_the_input_layout_and_ignore_global_history(self):
        rows, history = [], {}
        for word, a, b in (("第一", "ダイ", "イチ"), ("一番", "イチ", "バン"), ("一時", "イチ", "ジ"),
                           ("一杯", "イッ", "パイ"), ("一本", "イッ", "ポン"), ("一円", "イチ", "エン")):
            joined = [(word, a+b)]
            split = [(word[0], a), (word[1], b)]
            history[word] = dict(before=joined, after=split)
            for layout in (joined, split):
                units = [updated_unit(s, k, i, lambda _: (), {}) for i, (s, k) in enumerate(layout)]
                rows.append(dict(text=word, status="draft", number=len(rows)+1, units=units))
        history["一日"] = dict(before=[("一", "イチ"), ("日", "ニチ")], after=[("一日", "イチニチ")])
        self.assertFalse(remembered_layouts(history))
        for word, kana in (("第一人者", "ダイイチニンシャ"), ("一番", "ヒトツガイ"), ("第一", "ダイイッ")):
            rows.append(dict(text=word, status="draft", number=len(rows)+1,
                             units=[updated_unit(word, kana, 0, lambda _: (), {})]))
        doc = dict(state="bulk", sentences=rows)
        before = deepcopy(rows)
        self.assertTrue(refresh_contextual_boundary_choices(doc, lambda _: ()))
        self.assertFalse(refresh_contextual_boundary_choices(doc, lambda _: ()))
        for row, original in zip(rows, before):
            self.assertEqual(row["units"], original["units"])
            if row["number"] > 12:
                self.assertNotIn("learned_boundaries", row)
                continue
            choice, = row["learned_boundaries"]
            self.assertTrue(choice["contextual"])
            alternative, = choice["alternatives"]
            self.assertEqual(len(alternative) + len(row["units"]), 3)
            self.assertEqual("".join(u["reading"] for u in alternative), "".join(u["reading"] for u in row["units"]))
            self.assertTrue(all(u["ruby"] for u in alternative))
        doc["repeated_expressions"] = [dict(occurrences=[[1, 0, 2], [2, 0, 2]])]
        rows[2]["units"][0]["provisional_b"] = True
        self.assertTrue(refresh_contextual_boundary_choices(doc, lambda _: ()))
        self.assertFalse(any(r.get("learned_boundaries") for r in rows[:3]))

    def test_contextual_boundary_import_and_detailed_review_after_unskip(self):
        lookup = lambda _: ()
        units = [updated_unit(s, r, i, lookup, {}) for s, r, i in
                 [("一杯", "イッパイ", 0), ("一", "イッ", 2), ("杯", "パイ", 3)]]
        row = dict(number=7, text="一杯一杯", status="skip_source", restorable=dict(status="draft", units=units))
        doc = dict(number=1, state="bulk", revision="trial", sentences=[row])
        self.assertTrue(refresh_contextual_boundary_choices(doc, lookup))
        state = dict(boundary_history={})
        issue = dict(format="ja-yomi-review-issue-v1", submission=str(uuid4()), revisions={"1": "trial"},
                     operations=[dict(op="unskip", doc=1, sentence=7),
                                 dict(op="replace_range", doc=1, sentence=7, span=[0, 2], learned_boundary=True,
                                      units=[dict(surface="一", reading="イッ"), dict(surface="杯", reading="パイ")]),
                                 dict(op="mark_group", doc=1, sentence=7, span=[2, 4], learned_boundary=True),
                                 dict(op="approve_bulk", doc=1)])

        def review(cases):
            case, = cases.values()
            self.assertEqual(case["surface"], "一杯")
            return {key: dict(units=[dict(surface="一杯", reading="イッパイ")], note_ja="確認。") for key in cases}

        with TemporaryDirectory() as temp:
            bundle = Path(temp)
            (bundle / "documents").mkdir()
            (bundle / "index.json").write_text(json.dumps(dict(documents=[dict(number=1, revision="trial")])))
            (bundle / "documents/1.json").write_text(json.dumps(doc))
            _, updated = apply(bundle, issue, {}, state, request=review)
        self.assertEqual(updated[1]["state"], "detail")
        result, = updated[1]["sentences"]
        self.assertEqual([u["surface"] for u in result["units"]], ["一", "杯", "一杯"])
        self.assertEqual([note["span"] for note in result["detail"]], [[2, 4]])
        self.assertFalse(remembered_layouts(state["boundary_history"]))

    def test_remembered_dictionary_join_is_reversible_and_reading_specific(self):
        dictionary = annotation_dictionary()
        lookup = lambda word: dictionary_readings(word, dictionary)
        remembered = remembered_layouts({"1": dict(before=[("盛り", "モリ"), ("だくさん", "ダクサン")],
                                                   after=[("盛りだくさん", "モリダクサン")])})
        offered = dict(start=0, cut=2, end=6)
        rows = [dict(number=i, status="draft", text="盛りだくさん", dictionary_joins=[offered],
                     units=[dict(surface="盛り", reading=kana, start=0, end=2),
                            dict(surface="だくさん", reading="ダクサン", start=2, end=6)])
                for i, kana in enumerate(("モリ", "サカリ"), 1)]
        doc = dict(state="bulk", sentences=rows)
        original = rows[0]["units"][:]
        self.assertEqual(len(apply_learned_boundary_defaults(doc, remembered, dictionary, lookup)), 1)
        self.assertNotIn("dictionary_joins", rows[0])
        self.assertEqual(rows[0]["units"][0]["surface"], "盛りだくさん")
        self.assertEqual(rows[0]["learned_boundaries"][0]["alternatives"], [original])
        self.assertEqual(rows[1]["dictionary_joins"], [offered])
        self.assertEqual(apply_learned_boundary_defaults(doc, remembered, dictionary, lookup), [])

    def test_human_boundary_default_matches_whole_reading_and_can_be_undone(self):
        dictionary = annotation_dictionary()
        lookup = lambda word: dictionary_readings(word, dictionary)
        joined = [("私的", "ワタシテキ")]
        split = [("私", "ワタシ"), ("的", "テキ")]
        state = {"boundary_history": {"2:3:0:2": dict(before=joined, after=split)}}
        remembered = remembered_layouts(state["boundary_history"])
        units = [dict(start=0, end=2, surface="私的", reading=kana, target=True,
                      ruby=[[0, 2, kana]], choices=[], changes=[], review=[])
                 for kana in ("ワタシテキ", "シテキ")]
        doc = dict(number=1, revision="trial", state="bulk", split_readings={}, sentences=[
            dict(number=i, text="私的", status="draft", units=[unit]) for i, unit in enumerate(units, 1)])
        self.assertEqual(len(apply_learned_boundary_defaults(doc, remembered, dictionary, lookup)), 1)
        first, second = doc["sentences"]
        self.assertEqual([u["surface"] for u in first["units"]], ["私", "的"])
        self.assertEqual(second["units"], [units[1]])
        self.assertEqual(first["learned_boundaries"][0]["alternatives"], [[units[0]]])
        with TemporaryDirectory() as temp:
            bundle = Path(temp)
            (bundle / "documents").mkdir()
            (bundle / "index.json").write_text(json.dumps(dict(documents=[
                dict(number=1, revision="trial", display_number=1, state="bulk", count=2)])))
            (bundle / "documents/1.json").write_text(json.dumps(doc))
            issue = dict(format="ja-yomi-review-issue-v1", submission=str(uuid4()), revisions={"1": "trial"},
                         operations=[dict(op="replace_range", doc=1, sentence=1, span=[0, 2],
                                          learned_boundary=True,
                                          units=[dict(surface="私的", reading="ワタシテキ")]),
                                     dict(op="approve_bulk", doc=1)])
            _, updated = apply(bundle, issue, {}, state)
        self.assertEqual([u["surface"] for u in updated[1]["sentences"][0]["units"]], ["私的"])
        self.assertNotIn("learned_boundaries", updated[1]["sentences"][0])
        conflicts = remembered_layouts(state["boundary_history"])
        self.assertEqual(len(conflicts["私的", "ワタシテキ"]), 2)
        conflicted = dict(doc, sentences=[dict(first, units=[units[0]], learned_boundaries=[])])
        report, = apply_learned_boundary_defaults(conflicted, conflicts, dictionary, lookup)
        self.assertTrue(report["conflict"])
        self.assertEqual(conflicted["sentences"][0]["units"], [units[0]])

    def test_reading_omission_cues_exempt_exact_dictionary_matches(self):
        pairs = [("同類", "ドルイ"), ("一部", "イブ"), ("一部", "イチブ"),
                 ("変更", "ヘコウ"), ("未知", "ミチ"), ("試験", "シケオン")]
        readings = {"同類": ("ドウルイ", "ドルーイ"), "一部": ("イチブ",),
                    "変更": ("ヘコウ", "ヘンコウ"), "試験": ("シケン",)}
        with TemporaryDirectory() as temp:
            bundle = Path(temp)
            (bundle / "documents").mkdir()
            sentences = [dict(number=i, status="draft", units=[
                dict(start=0, end=len(surface), surface=surface, reading=reading, target=True)])
                for i, (surface, reading) in enumerate(pairs, 1)]
            (bundle / "documents/10.json").write_text(json.dumps(dict(sentences=sentences)))
            index = dict(documents=[dict(number=10, state="bulk")])
            with patch("yomi_dictionary_reading_cues.dictionary_readings", side_effect=lambda surface, _: readings.get(surface, ())):
                cues = reading_omission_cues(bundle, index, None)
            self.assertEqual(cues, {
                "10:1:0:2": dict(reading="ドルイ", candidates=["ドウルイ", "ドルーイ"]),
                "10:2:0:2": dict(reading="イブ", candidates=["イチブ"]),
            })

    def test_registration_refreshes_only_matching_unreviewed_boundaries(self):
        surface, reading = "なんだかんだ", "ナンダカンダ"
        form = dict(surface=surface, reading=reading,
                    sudachi=dict(connection=5, right_connection=5, cost=0, pos=["副詞", "*", "*", "*", "*", "*"]))
        pieces = [updated_unit("なん", "ナン", 0, lambda _: (), {}),
                  updated_unit("だ", "ダ", 2, lambda _: (), {}),
                  updated_unit("かんだ", "カンダ", 3, lambda _: (), {}),
                  updated_unit("と", "ト", 6, lambda _: (), {})]
        evidence = dict(reading="ダ", note_ja="読みの根拠", sources=[dict(url="https://example.com")])
        pieces[1]["web_evidence"] = evidence
        row = dict(number=101, text=surface + "と", status="draft", units=pieces)
        mismatched = deepcopy(row)
        mismatched["number"] = 102
        mismatched["units"][0]["reading"] = "ナニ"
        queued = dict(number=1, state="bulk", revision="old", sentences=[row, mismatched])
        done = dict(number=2, state="completed", revision="old", sentences=[row])
        with TemporaryDirectory() as temp:
            root = Path(temp)
            lexicon = root / "reviewed.json"
            lexicon.write_text("[]")
            store_registrations(lexicon, [form], event=dict(submission="test", date="2026-01-01"))
            (root / "documents").mkdir()
            for doc in (queued, done):
                (root / "documents" / f'{doc["number"]}.json').write_text(json.dumps(doc))
            index = dict(documents=[dict(number=d["number"], state=d["state"], revision="old") for d in (queued, done)])
            docs = {}
            self.assertEqual(refresh_queued_registrations(root, index, docs, lexicon, [form]), 1)
            self.assertEqual(set(docs), {1})
            updated, untouched = docs[1]["sentences"]
            self.assertEqual([(u["surface"], u["reading"]) for u in updated["units"]],
                             [(surface, reading), ("と", "ト")])
            self.assertEqual(json.dumps(updated["units"][1], sort_keys=True), json.dumps(pieces[-1], sort_keys=True))
            self.assertEqual(updated["search_evidence"], [
                dict(evidence, span=[2, 3], match_span=[0, 6], match_reading=reading)])
            self.assertEqual(json.dumps(untouched, sort_keys=True), json.dumps(mismatched, sort_keys=True))
            self.assertEqual(index["documents"][0]["revision"], docs[1]["revision"])
            self.assertEqual(index["documents"][1]["revision"], "old")
            self.assertEqual(refresh_queued_registrations(root, index, docs, lexicon, [form]), 0)

    def test_unread_kana_number_split_resolves_warning_without_a_model_call(self):
        unit = updated_unit("ポリ２", None, 0, lambda _: (), {})
        self.assertIsNone(missing_kana_number_split(dict(unit, surface="ポリA２")))
        self.assertIsNone(missing_kana_number_split(dict(unit, reading="ポリツー")))
        row = dict(number=5, status="draft", text="ポリ２", units=[unit])
        doc = dict(number=1, state="bulk", revision="old", sentences=[row], split_readings={})
        self.assertTrue(refresh_missing_kana_number_splits(doc))
        self.assertFalse(refresh_missing_kana_number_splits(doc))
        with TemporaryDirectory() as temp:
            bundle = Path(temp)
            (bundle / "documents").mkdir()
            (bundle / "documents/1.json").write_text(json.dumps(doc))
            (bundle / "index.json").write_text(json.dumps(dict(documents=[dict(number=1, revision="old")])))
            issue = dict(format="ja-yomi-review-issue-v1", submission=str(uuid4()), revisions={"1": "old"},
                         operations=[dict(op="split_reading", doc=1, sentence=5, span=[0, 3], choice=0),
                                     dict(op="approve_bulk", doc=1)])
            with patch("apply_yomi_review_issue.request_reviews", side_effect=AssertionError("unexpected model call")):
                _, docs = apply(bundle, issue, {}, {})
            self.assertEqual(docs[1]["state"], "completed")
            updated, = docs[1]["sentences"]
            self.assertEqual(updated["text"], "ポリ２")
            self.assertEqual([(u["surface"], u["reading"], u["ruby"], u["review"]) for u in updated["units"]],
                             [("ポリ", "ポリ", (), []), ("２", None, (), [])])

    def test_api_merge_split_uses_the_saved_context_and_is_optional_on_import(self):
        dictionary = annotation_dictionary()
        lookup = lambda s: dictionary_readings(s, dictionary)
        parts = [[0, 2, "80"], [2, 3, "年"], [3, 4, "代"]]
        baseline = dict(units=parts, sudachi_b=parts,
                        sudachi_meta=[dict(reading=r) for r in ("ハチジュウ", "ネン", "ダイ")])
        draft = dict(text="80年代", boundary_corrected=True, units=[dict(span=[2, 4])], sudachi_baseline=baseline)
        merged = updated_unit("年代", "ネンダイ", 2, lookup, {})
        merged["changes"] = ["Boundary correction"]
        row = dict(number=1, text=draft["text"], status="draft", units=[updated_unit("80", None, 0, lookup, {}), merged])
        doc = dict(number=1, state="bulk", revision="old", sentences=[row], split_readings={})

        def offer(names=None):
            return add_api_merge_splits(doc, {1: draft}, dictionary, lookup, names or {})

        self.assertEqual(offer({1: {(2, 4)}}), 0)
        draft["boundary_corrected"] = False
        self.assertEqual(offer(), 0)
        draft["boundary_corrected"] = True
        merged["reading"] = "ナゾ"
        self.assertEqual(offer(), 0)
        merged["reading"] = "ネンダイ"
        self.assertEqual(offer(), 1)
        self.assertEqual(offer(), 0)
        self.assertEqual(merged["split_suggestions"][0]["kind"], "api_merge")
        with TemporaryDirectory() as temp:
            bundle = Path(temp)
            (bundle / "documents").mkdir()
            (bundle / "documents/1.json").write_text(json.dumps(doc))
            (bundle / "index.json").write_text(json.dumps(dict(documents=[dict(number=1, revision="old")])))
            split = dict(op="split_reading", doc=1, sentence=1, span=[2, 4], choice=0)
            for edits, expected in [([], [("年代", "ネンダイ")]), ([split], [("年", "ネン"), ("代", "ダイ")])]:
                issue = dict(format="ja-yomi-review-issue-v1", submission=str(uuid4()), revisions={"1": "old"},
                             operations=[*edits, dict(op="approve_bulk", doc=1)])
                _, docs = apply(bundle, issue, {}, {})
                units = docs[1]["sentences"][0]["units"]
                self.assertEqual([(u["surface"], u["reading"]) for u in units[1:]], expected)

    def test_loop_choice_preserves_name_reading_and_imports(self):
        from build_yomi_pages import add_loop_choices
        dictionary = annotation_dictionary()
        lookup = lambda s: dictionary_readings(s, dictionary)
        tentative = dict(spans=[[0, 3]], units=[[0, 3, "水戸泉"]],
                         loops=[dict(span=[0, 3], alternative=["水戸", "泉"])])
        row = dict(number=1, text="水戸泉", status="boundary_review", tentative_boundary=tentative,
                   units=[updated_unit("水戸泉", "ミトイズミ", 0, lookup, {})])
        for _ in range(2):
            add_loop_choices(row, {}, dictionary, lookup)
        choice, = row["learned_boundaries"]
        parts = [dict(surface=u["surface"], reading=u["reading"]) for u in choice["alternatives"][0]]
        self.assertEqual(parts, [dict(surface="水戸", reading="ミト"), dict(surface="泉", reading="イズミ")])
        doc = dict(number=1, state="bulk", revision="old", sentences=[row], split_readings={})
        with TemporaryDirectory() as temp:
            bundle = Path(temp)
            (bundle / "documents").mkdir()
            (bundle / "documents/1.json").write_text(json.dumps(doc))
            (bundle / "index.json").write_text(json.dumps(dict(documents=[dict(number=1, revision="old")])))
            split = dict(op="replace_range", doc=1, sentence=1, span=[0, 3], learned_boundary=True, units=parts)
            issue = dict(format="ja-yomi-review-issue-v1", submission=str(uuid4()), revisions={"1": "old"},
                         operations=[split, dict(op="approve_bulk", doc=1)])
            _, docs = apply(bundle, issue, {}, {})
            actual = docs[1]["sentences"][0]
            self.assertEqual([u["surface"] for u in actual["units"]], ["水戸", "泉"])

    def test_bulk_candidate_split_applies_only_selected_offsets(self):
        surface, reading = "南めぐりん", "ミナミメグリン"
        unit = updated_unit(surface, reading, 0, lambda _: (), {})
        parts = [dict(surface="南", reading="ミナミ", ruby=[[0, 1, "ミナミ"]]),
                 dict(surface="めぐ", reading="メグ"), dict(surface="りん", reading="リン")]
        unit["split_suggestions"] = [dict(kind="dictionary_candidate", units=parts)]
        row = dict(number=1, text=surface, status="draft", units=[unit])
        doc = dict(number=1, state="bulk", revision="old", sentences=[row], split_readings={})
        with TemporaryDirectory() as temp:
            bundle = Path(temp)
            (bundle / "documents").mkdir()
            (bundle / "documents/1.json").write_text(json.dumps(doc))
            (bundle / "index.json").write_text(json.dumps(dict(documents=[dict(number=1, revision="old")])))
            split = dict(op="split_reading", doc=1, sentence=1, span=[0, len(surface)], choice=0)
            for cuts, expected in (
                ([1], [("南", "ミナミ"), ("めぐりん", "メグリン")]),
                ([3], [("南めぐ", "ミナミメグ"), ("りん", "リン")]),
                (None, [("南", "ミナミ"), ("めぐ", "メグ"), ("りん", "リン")]),
            ):
                with self.subTest(cuts=cuts):
                    edit = split if cuts is None else dict(split, cuts=cuts)
                    issue = dict(format="ja-yomi-review-issue-v1", submission=str(uuid4()), revisions={"1": "old"},
                                 operations=[edit, dict(op="approve_bulk", doc=1)])
                    _, docs = apply(bundle, issue, {}, {})
                    published, = docs[1]["sentences"]
                    self.assertEqual(published["text"], surface)
                    self.assertEqual([(u["surface"], u["reading"]) for u in published["units"]], expected)
                    self.assertEqual(tuple(published["units"][0]["ruby"]), ((0, 1, "ミナミ"),))
            for cuts in ([], [2], [1, 1], [3, 1]):
                with self.subTest(invalid=cuts), self.assertRaisesRegex(ValueError, "Split offsets"):
                    apply(bundle, dict(issue, operations=[dict(split, cuts=cuts), dict(op="approve_bulk", doc=1)]), {}, {})

    def test_candidate_split_registers_internal_b_boundaries(self):
        from sudachipy import Dictionary
        dictionary = Dictionary(dict="core")
        def lookup(surface):
            return dictionary_readings(surface, dictionary)

        surface, reading = "四文屋", "シモンヤ"
        unit = updated_unit(surface, reading, 0, lookup, {})
        candidate = dict(kind="candidate", span=[0, 3], surface=surface, reading=reading,
                         decision=dict(label="固有名詞", reason="店名", proposal=dict(lemma=surface, reading=reading,
                                       pos=["名詞", "固有名詞", "一般", "*", "*", "*"])))
        row = dict(number=1, text=surface, status="draft", units=[unit], dictionary=[candidate])
        doc = dict(number=1, state="bulk", sentences=[row], split_readings={})
        refresh = dictionary_candidate_splits(dictionary, lookup)
        self.assertEqual(refresh(doc), 1)
        self.assertEqual(refresh(doc), 0)
        suggestion, = unit["split_suggestions"]
        expected = [("四", "シ"), ("文", "モン"), ("屋", "ヤ")]
        self.assertEqual([(p["surface"], p["reading"]) for p in suggestion["units"]], expected)
        with TemporaryDirectory() as temp:
            bundle = Path(temp)
            (bundle / "documents").mkdir()
            (bundle / "documents/1.json").write_text(json.dumps(doc))
            (bundle / "index.json").write_text(json.dumps(dict(documents=[dict(number=1, revision="old")])))
            submission = str(uuid4())
            issue = dict(format="ja-yomi-review-issue-v1", submission=submission, revisions={"1": "old"},
                         dictionary_review=dict(disabled=[], enabled={
                             json.dumps([surface, reading], ensure_ascii=False, separators=(",", ":")):
                                 candidate["decision"]["proposal"]}),
                         operations=[dict(op="split_reading", doc=1, sentence=1, span=[0, 3], choice=0),
                                     dict(op="approve_bulk", doc=1)])
            state = {}
            lex = bundle / "test-lexicon.json"
            lex.write_text("[]")
            _, docs = apply(bundle, issue, {}, state, lexicon=lex)
            line, = docs[1]["sentences"]
            self.assertEqual(line["dictionary"][0]["kind"], "registered")
            self.assertEqual([(p["surface"], p["reading"]) for p in line["units"]], expected)
            form, = state["submissions"][submission]["dictionary_entries"]
            self.assertEqual(form["sudachi"]["reviewed_parts"], [list(p) for p in expected])
            store_registrations(lex, [form], directory=bundle)
            compiled = annotation_dictionary(source=lex, directory=bundle)
            morph = next(m for m in compiled.lookup(surface) if m.dictionary_id() > 0)
            self.assertEqual([(m.surface(), m.reading_form()) for m in morph.split(SplitMode.B)], expected)

    def test_prepared_digit_split(self):
        doc = dict(sentences=[dict(units=[dict(surface=s) for s in ("250D", "２５０Ｄ", "250kg", "AF1", "東京03")])])
        lookup = lambda s: ("トウキョウ",) if s == "東京" else ()
        self.assertTrue(prepare_digit_splits(doc, lookup))
        self.assertFalse(prepare_digit_splits(doc, lookup))
        words = doc["split_readings"]
        self.assertEqual(words, {"D":["ディー"], "Ｄ":["ディー"], "kg":["キログラム"],
                                 "AF":["エーエフ"], "東京":["トウキョウ"]})
        parts = [dict(surface="250", reading=None), dict(surface="D", reading="ディー")]
        self.assertTrue(preserves_split_reading(parts, "ニヒャクゴジュウディー", words))
        self.assertFalse(preserves_split_reading(parts, "ニヒャクゴジュウビー", words))
        self.assertFalse(preserves_split_reading(parts, "ニヒャクゴジュウディー", {}))
        parts[0]["reading"] = "ニヒャクゴジュウ"
        self.assertTrue(preserves_split_reading(parts, "ニヒャクゴジュウディー", words))
        self.assertFalse(preserves_split_reading(parts, "ニヒャクゴジュウイチディー", words))

    def test_split_english_number(self):
        for word, kana, digit, suffix in (("AF", "エーエフ", "1", "ワン"),
                                           ("DV", "ディーブイ", "8", "エイト"),
                                           ("X", "エックス", "２", "トゥー"),
                                           ("X", "エックス", "2", "ツー"),
                                           ("X", "エックス", "10", "テン")):
            parts = [dict(surface=word, reading=kana), dict(surface=digit, reading=None)]
            self.assertTrue(preserves_split_reading(parts, kana + suffix))
            self.assertFalse(preserves_split_reading(parts, kana + "スリー"))

    def test_split_with_digit_sequence(self):
        for digits in ("03", "０３", "0３"):
            parts = [dict(surface="東京", reading="トウキョウ"), dict(surface=digits, reading=None)]
            for suffix in ("", "ゼロサン", "レイサン"):
                self.assertTrue(preserves_split_reading(parts, "トウキョウ" + suffix))
            for suffix in ("サン", "ゼロヨン"):
                self.assertFalse(preserves_split_reading(parts, "トウキョウ" + suffix))

    def test_split_with_number_preserves_only_known_numeric_kana(self):
        parts = [dict(surface="第", reading="ダイ"), dict(surface="２０", reading=None),
                 dict(surface="回", reading="カイ")]
        for reading in ("ダイニジュッカイ", "ダイニジッカイ", "ダイカイ"):
            self.assertTrue(preserves_split_reading(parts, reading))
        for reading in ("ダイサンカイ", "ダイニジュッガイ", "ニジュッダイカイ"):
            self.assertFalse(preserves_split_reading(parts, reading))

    def test_free_candidate_split_saves_allocated_readings_or_escalates(self):
        surface, kana = "輝匠建業", "キショウケンギョウ"
        parts = [dict(surface="輝匠", reading="キショウ"), dict(surface="建業", reading="ケンギョウ")]
        unit = updated_unit(surface, kana, 0, lambda _: (), {})
        badge = dict(kind="candidate", span=[0, 4], surface=surface, reading=kana,
                     decision=dict(proposal=dict(lemma=surface, reading=kana,
                                                 pos=["名詞", "固有名詞", "一般", "*", "*", "*"])))
        row = dict(number=1, text=surface, status="draft", units=[unit], dictionary=[badge])
        doc = dict(number=1, state="bulk", sentences=[row], split_readings={})
        with TemporaryDirectory() as temporary:
            bundle = Path(temporary)
            (bundle / "documents").mkdir()
            (bundle / "documents/1.json").write_text(json.dumps(doc))
            (bundle / "index.json").write_text(json.dumps(dict(documents=[dict(number=1, revision="old")])))
            key = json.dumps([surface, kana], ensure_ascii=False, separators=(",", ":"))
            badge["decision"].update(label="固有名詞", reason="社名")
            (bundle / "documents/1.json").write_text(json.dumps(doc))
            issue = dict(format="ja-yomi-review-issue-v1", submission=str(uuid4()), revisions={"1": "old"},
                         operations=[dict(op="split_dictionary_candidate", doc=1, sentence=1, span=[0, 4],
                                          prior=kana, reading=kana, cuts=[2], units=parts),
                                     dict(op="approve_bulk", doc=1)],
                         dictionary_review=dict(disabled=[], enabled={key: badge["decision"]["proposal"]}))
            state = {}
            _, docs = apply(bundle, issue, {}, state, defer_dictionary=True)
            form, = state["submissions"][issue["submission"]]["dictionary_entries"]
            self.assertEqual(form["sudachi"]["reviewed_parts"], [["輝匠", "キショウ"], ["建業", "ケンギョウ"]])
            self.assertEqual(docs[1]["sentences"][0]["dictionary"][0]["pending_registration"], issue["submission"])

            doc["split_readings"] = {"輝匠": ["テルタク"]}
            (bundle / "documents/1.json").write_text(json.dumps(doc))
            changed = dict(issue, submission=str(uuid4()), operations=[
                dict(issue["operations"][0], allocated=parts,
                     units=[dict(parts[0], reading="テルタク"), parts[1]]), issue["operations"][1]],
                dictionary_review=dict(disabled=[], enabled={}))
            _, docs = apply(bundle, changed, {}, {}, defer_dictionary=True)
            saved, = docs[1]["sentences"]
            self.assertEqual([u["reading"] for u in saved["units"]], ["テルタク", "ケンギョウ"])
            self.assertNotIn("dictionary", saved)
            changed["operations"][0]["units"][0]["reading"] = "ウソ"
            with self.assertRaisesRegex(ValueError, "absent from the candidate snapshot"):
                apply(bundle, changed, {}, {}, defer_dictionary=True)

            def review(cases):
                case, = cases.values()
                self.assertEqual(case["preferred_surfaces"], [part["surface"] for part in selected])
                return {k: dict(units=selected, note_ja="読みの確認") for k in cases}

            for marks, selected in (([[0, 2]], parts[:1]), ([[2, 4]], parts[1:]), ([[0, 2], [2, 4]], parts)):
                marked = dict(issue, submission=str(uuid4()), operations=[
                    dict(issue["operations"][0], marks=marks), issue["operations"][1]],
                    dictionary_review=dict(disabled=[], enabled={}))
                _, docs = apply(bundle, marked, {}, {}, request=review, defer_dictionary=True)
                self.assertEqual(docs[1]["state"], "detail")
                saved, = docs[1]["sentences"]
                note, = saved["detail"]
                self.assertEqual(note["span"], [marks[0][0], marks[-1][1]])
                self.assertNotIn("dictionary", saved)
            marked["operations"][0]["marks"] = [[0, 1]]
            with self.assertRaisesRegex(ValueError, "distinct displayed unit"):
                apply(bundle, marked, {}, {}, request=review, defer_dictionary=True)
            for preserve in (True, False):
                submission = str(uuid4())
                action = dict(op="split_dictionary_candidate", doc=1, sentence=1, span=[0, 4],
                              prior=kana, reading=kana, cuts=[2])
                if preserve:
                    action["units"] = parts
                issue = dict(format="ja-yomi-review-issue-v1", submission=submission, revisions={"1": "old"},
                             operations=[action, dict(op="approve_bulk", doc=1)],
                             dictionary_review=dict(disabled=[], enabled={}))
                def request(cases):
                    self.assertFalse(preserve)
                    case, = cases.values()
                    self.assertEqual(case["preferred_surfaces"], ["輝匠", "建業"])
                    self.assertEqual(case["prior_units"], [dict(surface=surface, reading=kana)])
                    return {key: dict(units=parts, note_ja="社名を読み分けました。") for key in cases}
                state = {}
                _, docs = apply(bundle, issue, {}, state, request=request, defer_dictionary=True)
                saved, = docs[1]["sentences"]
                self.assertEqual(docs[1]["state"], "completed" if preserve else "detail")
                self.assertNotIn("dictionary", saved)
                self.assertEqual([{k: u[k] for k in ("surface", "reading")} for u in saved["units"]], parts)
                self.assertEqual(state["submissions"][submission]["dictionary_entries"], [])
                if not preserve:
                    self.assertEqual(saved["detail"][0]["original_reading"], kana)
                    _, rejected = apply(bundle, {**issue, "submission": str(uuid4())}, {}, {},
                                        request=lambda cases: {key: dict(units=[dict(surface=surface, reading=kana)],
                                                                         note_ja="保留") for key in cases})
                    line, = rejected[1]["sentences"]
                    self.assertEqual(line["units"][0]["reading"], kana)
                    self.assertEqual(line["detail"][0]["preferred_surfaces"], ["輝匠", "建業"])

    def test_inflected_dictionary_reading_is_available_before_and_after_splitting(self):
        dictionary = annotation_dictionary()
        lookup = lambda surface: dictionary_readings(surface, dictionary)
        surface, reading = "ネジ入って", "ネジハイッテ"
        unit = updated_unit(surface, reading, 0, lookup, {})
        row = dict(number=1, text=surface, status="draft", units=[unit], dictionary=[
            dict(kind="candidate", span=[0, len(surface)], surface=surface, reading=reading)])
        doc = dict(number=1, state="bulk", sentences=[row])
        refresh_splits = dictionary_candidate_splits(dictionary, lookup)
        self.assertEqual(refresh_splits(doc), 1)
        self.assertTrue(refresh_review_reading_choices(doc, lookup))
        self.assertFalse(refresh_review_reading_choices(doc, lookup))
        self.assertEqual(unit["reading"], reading)
        self.assertIn(dict(reading="ネジイッテ", ruby=[[2, 3, "イ"]]), unit["choices"])
        part = unit["split_suggestions"][0]["units"][1]
        self.assertEqual((part["surface"], part["reading"]), ("入って", "ハイッテ"))
        alternate = next(choice for choice in part["choices"] if choice["reading"] == "イッテ")
        self.assertEqual(tuple(map(tuple, alternate["ruby"])), ((0, 1, "イ"),))

    def test_search_footnote_survives_boundary_edits_and_archives_replaced_reading(self):
        evidence = dict(reading="ヘンカンメイジン", note_ja="製品ページに読みが明記されています。",
                        sources=[dict(url="https://example.com/product", title="Product")])
        units = [updated_unit("変換名人", evidence["reading"], 0, lambda _: (), {}),
                 updated_unit("です", "デス", 4, lambda _: (), {})]
        units[0]["web_evidence"] = evidence
        doc = dict(number=1, state="completed", revision="old", split_readings={}, sentences=[
            dict(number=5, status="draft", text="変換名人です", units=units)])
        state = {}
        with TemporaryDirectory() as temp:
            bundle = Path(temp)
            (bundle / "documents").mkdir()

            def replace(parts):
                (bundle / "documents/1.json").write_text(json.dumps(doc))
                entry = dict(number=1, state="completed", revision=doc["revision"], count=1)
                (bundle / "index.json").write_text(json.dumps(dict(documents=[entry])))
                issue = dict(format="ja-yomi-review-issue-v1", submission=str(uuid4()),
                             revisions={"1": doc["revision"]}, operations=[
                                 dict(op="replace_units", doc=1, sentence=5, units=[
                                     dict(surface=surface, reading=reading) for surface, reading in parts])])
                _, docs = apply(bundle, issue, {}, state)
                doc.update(docs[1])
                return doc["sentences"][0]

            split = replace([("変換", "ヘンカン"), ("名人", "メイジン"), ("です", "デス")])
            self.assertEqual(split["search_evidence"], [dict(evidence, span=[0, 4])])
            merged = replace([("変換名人です", "ヘンカンメイジンデス")])
            self.assertEqual(merged["search_evidence"], [
                dict(evidence, span=[0, 4], match_span=[0, 6], match_reading="ヘンカンメイジンデス")])
            split_again = replace([("変換", "ヘンカン"), ("名人", "メイジン"), ("です", "デス")])
            self.assertEqual(split_again["search_evidence"], [dict(evidence, span=[0, 4])])
            self.assertNotIn("search_evidence_history", state)
            changed = replace([("変換", "ヘンカン"), ("名人", "メイニン"), ("です", "デス")])
            self.assertNotIn("search_evidence", changed)
            self.assertEqual(state["search_evidence_history"]["1:5"][0]["notes"], [dict(evidence, span=[0, 4])])

    def test_legacy_approval_imports_and_defers_missing_ruby_without_a_model_call(self):
        with TemporaryDirectory() as temp:
            bundle = Path(temp)
            (bundle / "documents").mkdir()
            doc = dict(number=1, state="bulk", revision="old", sentences=[
                dict(number=5, status="draft", text="めちゃ×2", units=[
                    dict(start=0, end=5, surface="めちゃ×2", reading=None, target=False, ruby=[], choices=[],
                         review=[], changes=[])]),
                dict(number=6, status="draft", text="123", units=[
                    dict(start=0, end=3, surface="123", reading=None, target=False, ruby=[], choices=[],
                         review=[], changes=[])])])
            entry = dict(number=1, state="bulk", revision="old", count=2)
            (bundle / "documents/1.json").write_text(json.dumps(doc))
            (bundle / "index.json").write_text(json.dumps(dict(documents=[entry])))
            issue = dict(format="ja-yomi-review-issue-v1", submission=str(uuid4()), revisions={"1": "old"},
                         operations=[dict(op="approve_bulk", doc=1)])
            with patch("apply_yomi_review_issue.request_reviews", side_effect=AssertionError("unexpected model call")):
                index, docs = apply(bundle, issue, {}, {})
            self.assertEqual(index["submission_receipts"][issue["submission"]]["status"], "applied")
            self.assertEqual(docs[1]["state"], "detail")
            first, second = docs[1]["sentences"]
            self.assertEqual(first["detail"][0]["span"], [0, 5])
            self.assertIn("missing_required_ruby", first["units"][0]["review"])
            self.assertNotIn("detail", second)

    @patch("apply_yomi_review_issue.APIQueryCache")
    @patch("apply_yomi_review_issue.search", side_effect=AssertionError("Unexpected detail search"))
    @patch("apply_yomi_review_issue.chat_query")
    def test_historical_kana_in_detail_review(self, query, search, _):
        def reply(cache, body, parse, *, validation_retries):
            self.assertEqual(validation_retries, 0)
            result = {"1": dict(units=[dict(surface="よゐこ", reading="ヨヰコ")],
                                note_ja="コンビ名です。", search_lead=None)}
            return parse(dict(choices=[dict(finish_reason="stop", message=dict(content=json.dumps(result)))])), False
        query.side_effect = reply
        answer = request_reviews({"1": dict(surface="よゐこ", sentence="「⟦よゐこ⟧」")})
        self.assertEqual(answer["1"]["units"], [dict(surface="よゐこ", reading="ヨイコ")])
        for reading in (None, "ヨヰコ", "ヨイコ"):
            unit = updated_unit("よゐこ", reading, 7, lambda _: (), {})
            self.assertEqual((unit["reading"], unit["target"], unit["ruby"]), ("ヨイコ", False, ()))
        with self.assertRaises(ValueError):
            updated_unit("よゐこ", "ヨエコ", 7, lambda _: (), {})

    @patch("apply_yomi_review_issue.APIQueryCache")
    @patch("apply_yomi_review_issue.search", side_effect=AssertionError("Unexpected detail search"))
    @patch("apply_yomi_review_issue.chat_query")
    def test_kana_and_punctuation_keep_boundary_review_without_web_search(self, query, search, _):
        cases = {str(i): dict(surface=surface, sentence=f"⟦{surface}⟧", comment=None)
                 for i, surface in enumerate(("あま〜い", "あま～い", "ｱﾏｰｲ", "、", "。", "「カナ・かな」", "☆", "〇〇", "♪️"))}
        query.return_value = ({
            key: dict(units=[dict(surface=case["surface"], reading="アマーイ")],
                      note_ja="ひとまとまりです。", search_lead="Search anyway")
            for key, case in cases.items()
        }, False)
        from apply_yomi_review_issue import skip_detail_search
        for surface in ("f外", "佐藤、", "Mt.", "100均", "㎜", "＋α"):
            self.assertFalse(skip_detail_search(surface), surface)
        result = request_reviews(cases)
        self.assertEqual(result["0"]["units"], [dict(surface="あま〜い", reading="アマーイ")])
        search.assert_not_called()
        query.assert_called_once()

    @patch("apply_yomi_review_issue.APIQueryCache")
    @patch("apply_yomi_review_issue.search")
    @patch("apply_yomi_review_issue.chat_query")
    def test_inconclusive_search_can_replace_one_draft_reading_provisionally(self, query, search, _):
        query.return_value = ({"case": dict(units=[dict(surface="f外", reading="エフソト")],
                                           note_ja="暫定。", search_lead="f外の読み方")}, False)
        search.return_value = dict(reading="エフガイ?", search_count=3, findings_ja="関連表記から推定。")
        cases = {"case": dict(surface="f外", sentence="⟦f外⟧から失礼します。", before=[], after=[],
                              choices=[], comment=None)}
        result = request_reviews(cases)["case"]
        self.assertEqual(result["units"], [dict(surface="f外", reading="エフガイ")])
        self.assertTrue(result["provisional_reading"])
        self.assertNotIn("web_evidence", result)

    def test_failed_reading_search_records_only_still_provisional_public_units(self):
        unit = dict(start=0, end=3, surface="久保島", reading="クボシマ", review=["uncertain_reading"])
        record = dict(number=9512, span=[0, 3], surface="久保島", reading="クボシマ",
                      status="review", web=dict(search_count=3, reading="クボシマ?"))
        doc = dict(sentences=[dict(number=9512, units=[unit]), dict(number=9513, units=[unit])])
        report = dict(reading_review=dict(decisions={
            "first": record, "resolved": dict(record, number=9513, status="resolved"),
        }))
        notes = {}
        record_unconfirmed_reading_searches(doc, report, notes)
        self.assertEqual(notes, {"9512": [[0, 3]]})
        unit["reading"] = "クボジマ"
        notes.clear()
        record_unconfirmed_reading_searches(doc, report, notes)
        self.assertEqual(notes, {})

    def test_boundary_match_badge_requires_corrected_unit_and_exact_dictionary_reading(self):
        report = dict(candidates={
            "1": dict(surface="引き出物", reading="ヒキデモノ", status="existing_surface", evidence=[
                dict(number=8528, span=[0, 4], boundary_change=True),
                dict(number=8529, span=[0, 4], boundary_change=False),
                dict(number=8530, span=[0, 4], boundary_change=True),
                dict(number=8531, span=[0, 4], boundary_change=True),
            ]),
        })
        unit = dict(start=0, end=4, surface="引き出物", reading="ヒキデモノ", changes=["Boundary correction"])
        doc = dict(sentences=[
            dict(number=8528, units=[unit]),
            dict(number=8529, units=[unit]),
            dict(number=8530, units=[dict(unit, reading="ヒキダシモノ")]),
            dict(number=8531, units=[dict(unit, changes=[])]),
        ])
        matches = dictionary_boundary_matches(report)
        self.assertTrue(refresh_dictionary_boundary_matches(doc, matches))
        self.assertEqual([row["number"] for row in doc["sentences"] if "dictionary" in row], [8528])
        self.assertEqual(doc["sentences"][0]["dictionary"],
                         [dict(kind="boundary_match", span=[0, 4], surface="引き出物", reading="ヒキデモノ")])
        self.assertEqual(unit["changes"], ["Boundary correction"])
        self.assertFalse(refresh_dictionary_boundary_matches(doc, matches))

    def test_registration_requires_surviving_unit_or_prepared_inflection(self):
        forms = {("習", "シュウ"): "name", ("相まっ", "アイマッ"): "verb"}
        baseline = dict(units=[[0, 1, "習"], [1, 2, "字"], [2, 6, "相まって"]],
                        sudachi_b=[[0, 1, "習"], [1, 2, "字"], [2, 5, "相まっ"], [5, 6, "て"]],
                        sudachi_meta=[dict(user_dictionary=True, reading=r) for r in ("シュウ", "ジ", "アイマッ", "テ")])
        units = [dict(span=[0, 2], surface="習字"), dict(span=[2, 6], surface="相まって")]
        badges = registered_usage_badges(baseline, units, forms, {("相まっ", "アイマッ")})
        self.assertEqual([(b["surface"], b["usage_span"]) for b in badges], [("相まっ", (2, 6))])
        badges.append(dict(kind="registered", span=[0, 1], surface="習", reading="シュウ", review_registered=True))
        row = dict(status="draft", dictionary=badges, units=[
            dict(start=a, end=b, changes=[]) for a, b in [(0, 2), (2, 6)]])
        seen = {}
        self.assertTrue(mark_first_dictionary_uses(dict(number=1, state="bulk", sentences=[row]), forms, seen))
        self.assertEqual(seen, {"verb": 1})
        self.assertEqual(row["units"][0]["changes"], [])
        self.assertEqual(row["units"][1]["changes"], [FIRST_DICTIONARY_USE])

    def test_dictionary_first_use_survives_publication_until_approval(self):
        def row(number, surface, reading, *, status="draft", actual=True):
            return dict(number=number, status=status,
                        units=[dict(start=0, end=len(surface), surface=surface, changes=[])],
                        dictionary=[dict(kind="registered", span=[0, len(surface)], surface=surface, reading=reading,
                                         review_registered=actual)])

        forms = {("ざっと", "ザット"): "adverb", ("仮る", "カル"): "verb", ("仮た", "カタ"): "verb",
                 ("ならでは", "ナラデハ"): "historical"}
        historical = dict(number=8, state="completed", sentences=[row(80, "ならでは", "ナラデハ")])
        sentences = [
            row(90, "ざっと", "ザット", actual=False),
            row(91, "ざっと", "ザット", status="skip_source"),
            row(92, "ざっと", "ザット"),
            row(93, "ざっと", "ザット"),
            row(94, "仮た", "カタ"),
            row(95, "仮る", "カル"),
        ]
        first = dict(number=1, state="bulk", revision="r1", sentences=sentences)
        later = dict(number=2, state="bulk", sentences=[row(96, "仮る", "カル"), row(97, "ならでは", "ナラデハ")])
        first_uses = {}
        self.assertFalse(mark_first_dictionary_uses(historical, forms, first_uses))
        self.assertTrue(mark_first_dictionary_uses(first, forms, first_uses))
        self.assertFalse(mark_first_dictionary_uses(later, forms, first_uses))
        self.assertEqual([s["number"] for s in sentences if FIRST_DICTIONARY_USE in s["units"][0]["changes"]], [92, 94])
        self.assertEqual(first_uses, {"adverb": 1, "verb": 1, "historical": True})
        sentences[2]["units"][0]["changes"].append("Boundary correction")

        with TemporaryDirectory() as temporary:
            bundle = Path(temporary)
            (bundle / "documents").mkdir()
            (bundle / "documents/1.json").write_text(json.dumps(first))
            (bundle / "index.json").write_text(json.dumps(
                dict(documents=[dict(number=1, revision="r1")], dictionary_first_uses=first_uses)))
            issue = dict(format="ja-yomi-review-issue-v1", submission=str(uuid4()), revisions={"1": "r1"},
                         operations=[dict(op="approve_bulk", doc=1)])
            index, docs = apply(bundle, issue, {}, {})
        reviewed = docs[1]["sentences"][2]
        self.assertEqual(reviewed["units"][0]["changes"], ["Boundary correction"])
        self.assertEqual(reviewed["dictionary"], sentences[2]["dictionary"])
        self.assertEqual(index["dictionary_first_uses"], {"adverb": True, "verb": True, "historical": True})
        self.assertFalse(mark_first_dictionary_uses(later, forms, index["dictionary_first_uses"]))

    @patch("yomi_api_cache._api_query", side_effect=AssertionError("Unexpected API call"))
    def test_preselected_html_entity_row_is_omitted_before_annotation_and_publication(self, _):
        text = "星を&nbsp;観察しました。"
        source = {"rows": [dict(number=1, text=text, status="ready_for_reading")]}
        documents = {"documents": [dict(text=text, sentences=[dict(number=1, start=0, end=len(text))])]}
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            receipts = root / "receipts"
            summary = annotate(source, documents, receipts, verbose=False)
            self.assertEqual(summary["rows"], {"filtered_html_entity": 1})
            drafts = json.loads((receipts / "04-reading.json").read_bytes())
            reviewed = json.loads((receipts / "06-reading-review.json").read_bytes())
            self.assertEqual(drafts["rows"][0]["text"], text)
            output = root / "pages"
            build(reviewed, drafts, source, [dict(number=1, sentences=[1])], output)
            public = json.loads((output / "documents/1.json").read_bytes())
            self.assertEqual((public["sentences"], public["state"]), ([], "excluded"))
            entry, = json.loads((output / "index.json").read_bytes())["documents"]
            self.assertEqual((entry["number"], entry["count"]), (1, 0))

    @patch("yomi_api_cache._api_query", side_effect=AssertionError("Unexpected annotation API call"))
    def test_kangxi_radicals_skip_annotation_and_preserve_original_text(self, _):
        text = "お客様の⽇本円は、信託銀⾏にて分別管理されます。"
        source = {"rows": [dict(number=1, text=text, status="ready_for_reading")]}
        documents = {"documents": [dict(text=text, sentences=[dict(number=1, start=0, end=len(text))])]}
        with TemporaryDirectory() as temporary, patch("yomi_annotation_pipeline.content.run",
                                                      return_value=(source, documents, {})):
            root = Path(temporary)
            receipts = root / "receipts"
            self.assertEqual(annotate(source, documents, receipts, verbose=False)["rows"], {"skip_source": 1})
            drafts = json.loads((receipts / "04-reading.json").read_bytes())
            reviewed = json.loads((receipts / "06-reading-review.json").read_bytes())
            output = root / "pages"
            build(reviewed, drafts, source, [dict(number=1, sentences=[1])], output)
            row, = json.loads((output / "documents/1.json").read_bytes())["sentences"]
            self.assertEqual(row, dict(number=1, text=text, status="skip_source", source_skip_note=KANGXI_SKIP_NOTE))

    def test_kangxi_skip_keeps_completed_annotations_and_existing_skip(self):
        row = dict(number=1, text="⼀⿕", status="draft", units=[dict(reading="イチ")])
        doc = dict(state="completed", sentences=[row, dict(number=2, text="日一", status="draft"),
                                                 dict(number=3, text="⼀", status="skip_human")])
        self.assertIsNone(KANGXI_RADICAL.search("日一"))
        self.assertEqual(mark_kangxi_radical_skips(doc), [1])
        self.assertEqual(row, dict(number=1, text="⼀⿕", status="skip_source", units=[dict(reading="イチ")],
                                   status_before_skip="draft", source_skip_note=KANGXI_SKIP_NOTE))
        self.assertEqual(doc["state"], "completed")
        self.assertEqual(doc["sentences"][2]["status"], "skip_human")
        self.assertFalse(mark_kangxi_radical_skips(doc))

    def test_pages_preserves_other_ruby_when_one_reading_is_missing(self):
        text = "漢字とxyz。"
        tokenize = sudachi_b(reviewed=True)
        prepared = prepare_annotation(text, tokenize)
        _, units = reading_view(prepared, prepared["units"])
        for unit in units:
            if "number" in unit:
                attach_reading(unit, "カンジ" if unit["surface"] == "漢字" else None)
        row = dict(number=1, status="draft", text=text, units=units, sudachi_baseline=prepared)
        project_drafts([row])
        with TemporaryDirectory() as temporary:
            output = Path(temporary) / "pages"
            drafts = {"rows": [row]}
            source = {"rows": [dict(number=1, text=text, status="ready_for_reading")]}
            build(drafts, drafts, source, [dict(number=1, sentences=[1])], output)
            sentence, = json.loads((output / "documents/1.json").read_bytes())["sentences"]
        by_surface = {unit["surface"]: unit for unit in sentence["units"]}
        self.assertEqual(by_surface["漢字"]["reading"], "カンジ")
        self.assertTrue(by_surface["漢字"]["ruby"])
        self.assertIsNone(by_surface["xyz"]["reading"])
        self.assertTrue(by_surface["xyz"]["target"])
        self.assertEqual(by_surface["xyz"]["review"], ["no_candidate"])

    def test_receipts_track_applied_and_stale_submissions(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            bundle = root / "pages"
            (bundle / "documents").mkdir(parents=True)
            doc = dict(number=1, state="bulk", revision="r1", sentences=[dict(number=1, status="draft")])
            (bundle / "documents/1.json").write_text(json.dumps(doc))
            (bundle / "index.json").write_text(json.dumps(dict(documents=[doc])))
            submission, stale = str(uuid4()), str(uuid4())
            issue = dict(format="ja-yomi-review-issue-v1", submission=submission, revisions={"1": "r1"},
                         operations=[dict(op="approve_bulk", doc=1)])
            index, docs = apply(bundle, issue, {}, {})
            self.assertEqual(index["submission_receipts"][submission], {"status": "applied"})
            self.assertEqual(docs[1]["state"], "completed")
            with self.assertRaises(StaleReviewIssue):
                apply(bundle, {**issue, "submission": stale, "revisions": {"1": "r0"}}, {}, {})
            public_receipt(index, stale, "rejected", issue=12, reason="Stale revision")
            write_bundle(bundle, root / "next", index, docs)
            receipts = json.loads((root / "next/index.json").read_bytes())["submission_receipts"]
            self.assertEqual(receipts, {submission: {"status": "applied"},
                                        stale: {"status": "rejected", "issue": 12, "reason": "Stale revision"}})

    def test_completed_reading_correction_stays_completed_but_clear_opens_detail(self):
        old = dict(reading="ボシ", ruby=[[0, 2, "ボシ"]])
        choice = dict(reading="ハハコ", ruby=[[0, 2, "ハハコ"]])
        unit = dict(surface="母子", start=0, end=2, choices=[old, choice], target=True, changes=[], review=[], **old)
        row = dict(number=1, status="draft", text="母子", units=[unit])
        entry = dict(number=1, revision="base", state="completed")
        edit = dict(doc=1, sentence=1, span=[0, 2], prior="ボシ")
        issue = dict(format="ja-yomi-review-issue-v1", submission=str(uuid4()), revisions={"1": "base"})
        with TemporaryDirectory() as temporary:
            bundle = Path(temporary)
            (bundle / "documents").mkdir()
            (bundle / "documents/1.json").write_text(json.dumps(dict(entry, sentences=[row])))
            (bundle / "index.json").write_text(json.dumps(dict(documents=[entry])))
            index, docs = apply(bundle, dict(issue, operations=[dict(edit, op="reading", reading="ハハコ")]), {}, {})
            self.assertEqual(index["documents"][0]["state"], "completed")
            self.assertEqual(docs[1]["state"], "completed")
            self.assertEqual(docs[1]["sentences"][0]["units"][0]["reading"], "ハハコ")

            def review(cases):
                key, = cases
                return {key: dict(units=[dict(surface="母子", reading="ハハコ")], note_ja="確認結果")}

            _, docs = apply(bundle, dict(issue, operations=[dict(edit, op="clear")]), {}, {}, request=review)
            self.assertEqual(docs[1]["state"], "detail")

    def test_clear_range_and_comment_reopen_detailed_review(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            bundle = root / "pages"
            (bundle / "documents").mkdir(parents=True)
            forms = [("お", "オ"), ("茶", "チャ"), ("屋", "ヤ"), ("さん", "サン")]
            units = []
            for surface, reading in forms:
                start = units[-1]["end"] if units else 0
                units.append(dict(start=start, end=start + len(surface), surface=surface, reading=reading,
                                  target=surface in {"茶", "屋"}, choices=[], ruby=[], review=[], changes=[]))
            row = dict(number=1, status="draft", text="お茶屋さん", units=units)
            doc = dict(number=10, state="bulk", revision="base", sentences=[row])
            (bundle / "documents/10.json").write_text(json.dumps(doc))
            (bundle / "index.json").write_text(json.dumps(dict(documents=[dict(number=10, revision="base",
                                                                                 state="bulk")])))
            submitted = str(uuid4())
            issue = dict(format="ja-yomi-review-issue-v1", submission=submitted, revisions={"10": "base"},
                         operations=[dict(op="mark_kana", doc=10, sentence=1, span=[0, 1], prior="オ"),
                                     dict(op="clear", doc=10, sentence=1, span=[1, 2], prior="チャ"),
                                     dict(op="clear", doc=10, sentence=1, span=[2, 3], prior="ヤ"),
                                     dict(op="mark_kana", doc=10, sentence=1, span=[3, 5], prior="サン"),
                                     dict(op="approve_bulk", doc=10)])
            proposed = [dict(surface=w, reading=r) for w, r in (("お茶", "オチャ"), ("屋", "ヤ"), ("さん", "サン"))]

            def review(cases):
                key, = cases
                self.assertEqual(cases[key]["surface"], "お茶屋さん")
                self.assertEqual(cases[key]["comment"], expected_comment)
                return {key: dict(units=proposed, note_ja="確認結果")}

            expected_comment = None
            state = {}
            index, docs = apply(bundle, issue, {}, state, request=review)
            self.assertEqual(docs[10]["state"], "detail")
            updated = docs[10]["sentences"][0]
            self.assertEqual(updated["detail"][0]["span"], [0, 5])
            self.assertEqual([u["surface"] for u in updated["units"]], ["お茶", "屋", "さん"])
            self.assertIn("茶", docs[10]["split_readings"])
            next_bundle = root / "next"
            write_bundle(bundle, next_bundle, index, docs)
            comment_id = str(uuid4())
            expected_comment = "茶屋さんの区切りを確認してください。"
            comment_issue = dict(format=issue["format"], submission=comment_id, revisions={"10": docs[10]["revision"]},
                                 operations=[dict(op="review_comment", doc=10, sentence=1, comment=expected_comment),
                                             dict(op="approve_details", doc=10)])
            conflict = dict(comment_issue, operations=[
                dict(op="replace_range", doc=10, sentence=1, span=[0, 5], units=proposed),
                *comment_issue["operations"]])
            with self.assertRaisesRegex(ValueError, "both a comment and annotation edits"):
                apply(next_bundle, conflict, {}, state, request=review)
            _, updated_docs = apply(next_bundle, comment_issue, {}, state, request=review)
            self.assertEqual(updated_docs[10]["state"], "detail")
            self.assertEqual(len(updated_docs[10]["sentences"][0]["detail"]), 1)

    def test_word_salad_skip_keeps_ruby_and_can_be_restored(self):
        text = "通って。"
        prepared = prepare_fixed_annotation(text)
        _, units = reading_view(prepared, prepared["units"])
        attach_reading(units[0], "トオッテ")
        draft = dict(number=1, text=text, status="draft", units=units)
        project_drafts([draft])
        reason = "誤訳が繰り返されている。"
        with TemporaryDirectory() as temp:
            bundle = Path(temp) / "pages"
            build(dict(rows=[dict(draft, word_salad_reason=reason)]), dict(rows=[draft]),
                  dict(rows=[dict(prepared, number=1, status="ready_for_reading")]),
                  [dict(number=10, sentences=[1])], bundle)
            doc = json.loads((bundle / "documents/10.json").read_bytes())
            self.assertEqual((doc["state"], doc["skipped"], doc["word_salad_reason"]), ("bulk", True, reason))
            self.assertTrue(json.loads((bundle / "index.json").read_bytes())["documents"][0]["skipped"])
            def submit(*ops):
                issue = dict(format="ja-yomi-review-issue-v1", submission=str(uuid4()),
                             revisions={"10": doc["revision"]}, operations=[dict(doc=10, op=op) for op in ops])
                index, docs = apply(bundle, issue, {}, {})
                (bundle / "index.json").write_text(json.dumps(index))
                (bundle / "documents/10.json").write_text(json.dumps(docs[10]))
                self.assertEqual(bool(index["documents"][0].get("skipped")), bool(docs[10].get("skipped")))
                return docs[10]
            doc = submit("unskip")
            self.assertNotIn("word_salad_reason", doc)
            doc = submit("skip", "approve_bulk")
            self.assertTrue(doc["skipped"])
            doc = submit("unskip")
            self.assertEqual(doc["state"], "bulk")
            doc = submit("approve_bulk")
            doc = submit("skip")
            doc = submit("unskip")
            self.assertEqual(doc["state"], "completed")
        self.assertFalse(doc["skipped"])
        self.assertNotIn("word_salad_reason", doc)
        self.assertEqual(doc["sentences"][0]["units"][0]["ruby"], [[0, 1, "トオ"]])

    def test_nanika_and_nanka_are_selectable_with_or_without_a_cut(self):
        for current, other in (("ナン", "ナニ"), ("ナニ", "ナン")):
            def part(surface, reading):
                return dict(surface=surface, reading=reading, target=surface != "か",
                            choices=[dict(reading=reading, ruby=[[0, 1, current]])] if surface != "か" else [])

            whole = part("何か", current + "カ")
            first = part("何", current)
            whole["split_suggestions"] = [dict(units=[first, part("か", "カ")])]
            doc = dict(sentences=[dict(units=[whole])])
            self.assertTrue(refresh_review_reading_choices(doc, lambda _: ()))
            self.assertFalse(refresh_review_reading_choices(doc, lambda _: ()))
            for unit, suffix in ((whole, "カ"), (first, "")):
                self.assertEqual(unit["reading"], current + suffix)
                self.assertEqual(unit["choices"][1], dict(reading=other + suffix, ruby=[[0, 1, other]]))

    def test_nado_tie_breaker_completes_the_api_reading(self):
        text = "等。"
        prepared = prepare_annotation(text, sudachi_b(reviewed=True))
        prepared["sudachi_meta"] = [dict(reading="トウ"), dict(reading="。")]
        drafts, reviewed = [], []
        for number, reading in enumerate(("トウ", "ナド"), 1):
            _, units = reading_view(prepared, prepared["units"])
            attach_reading(units[0], "ナド")
            drafts.append(dict(number=number, text=text, status="draft", units=units))
            reviewed.append(dict(drafts[-1], units=[dict(units[0], reading=reading, nado_review_reading=reading),
                                                    *units[1:]]))
        project_drafts(reviewed)
        source = dict(rows=[dict(prepared, number=n, status="ready_for_reading") for n in (1, 2)])
        with TemporaryDirectory() as temp:
            bundle = Path(temp) / "pages"
            build(dict(rows=reviewed), dict(rows=drafts), source, [dict(number=1, sentences=[1, 2])], bundle)
            rows = json.loads((bundle / "documents/1.json").read_bytes())["sentences"]
            self.assertEqual([r["units"][0]["changes"] for r in rows],
                             [[], ["Reading differs from prepared Sudachi"]])

    def test_both_tootte_and_kayotte_are_selectable_with_ruby_on_the_kanji(self):
        text = "通って。"
        prepared = prepare_annotation(text, sudachi_b(reviewed=True))
        _, units = reading_view(prepared, prepared["units"])
        attach_reading(units[0], "トオッテ")
        draft = dict(number=1, text=text, status="draft", units=units)
        project_drafts([draft])
        source = dict(rows=[dict(prepared, number=1, status="ready_for_reading")])
        with TemporaryDirectory() as temp:
            bundle = Path(temp) / "pages"
            build(dict(rows=[draft]), dict(rows=[draft]), source, [dict(number=10, sentences=[1])], bundle)
            doc = json.loads((bundle / "documents/10.json").read_bytes())
            unit = doc["sentences"][0]["units"][0]
            self.assertEqual(unit["reading"], "トオッテ")
            self.assertEqual(unit["choices"], [
                dict(reading="トオッテ", ruby=[[0, 1, "トオ"]]),
                dict(reading="カヨッテ", ruby=[[0, 1, "カヨ"]]),
            ])
            issue = dict(format="ja-yomi-review-issue-v1", submission=str(uuid4()),
                         revisions={"10": doc["revision"]}, operations=[
                             dict(op="reading", doc=10, sentence=1, span=[0, 3], prior="トオッテ", reading="カヨッテ"),
                             dict(op="approve_bulk", doc=10),
                         ])
            _, docs = apply(bundle, issue, {}, {})
            changed = docs[10]["sentences"][0]["units"][0]
            self.assertEqual((changed["reading"], changed["ruby"]), ("カヨッテ", [[0, 1, "カヨ"]]))

    def test_standard_letter_name_is_selectable_when_contextual_reading_is_assigned(self):
        with TemporaryDirectory() as temp:
            for letter, numeral in [("R", "2"), ("Ｒ", "２"), ("r", "2")]:
                with self.subTest(letter=letter):
                    text = letter + numeral
                    prepared = prepare_annotation(text, sudachi_b(reviewed=True))
                    _, units = reading_view(prepared, prepared["units"])
                    attach_reading(units[0], "レイワ")
                    draft = dict(number=1, text=text, status="draft", units=units)
                    project_drafts([draft])
                    source = dict(rows=[dict(number=1, text=text, units=prepared["units"], status="ready_for_reading")])
                    bundle = Path(temp) / str(ord(letter))
                    build(dict(rows=[draft]), dict(rows=[draft]), source, [dict(number=10, sentences=[1])], bundle)
                    doc = json.loads((bundle / "documents/10.json").read_bytes())
                    first, second = doc["sentences"][0]["units"]
                    self.assertEqual((first["surface"], first["reading"]), (letter, "レイワ"))
                    self.assertEqual(first["choices"].count(dict(reading="アール", ruby=[[0, 1, "アール"]])), 1)
                    self.assertEqual((second["surface"], second["ruby"], second["choices"]), (numeral, [], []))
                    issue = dict(format="ja-yomi-review-issue-v1", submission=str(uuid4()),
                                 revisions={"10": doc["revision"]}, operations=[
                                     dict(op="reading", doc=10, sentence=1, span=[0, 1], prior="レイワ", reading="アール"),
                                     dict(op="approve_bulk", doc=10),
                                 ])
                    _, docs = apply(bundle, issue, {}, {})
                    self.assertEqual(docs[10]["sentences"][0]["units"][0]["reading"], "アール")

    def test_explicit_no_reading_does_not_escalate_but_clearing_an_omission_does(self):
        text = "七五三w。"
        prepared = prepare_annotation(text, sudachi_b(reviewed=True))
        _, units = reading_view(prepared, prepared["units"])
        celebration, laughter = [unit for unit in units if unit.get("allow_no_reading")]
        attach_reading(celebration, "シチゴサン")
        draft = dict(number=1, text=text, status="draft", units=units)
        project_drafts([draft])
        source = dict(rows=[dict(number=1, text=text, units=prepared["units"], status="ready_for_reading")])
        with TemporaryDirectory() as temp:
            bundle = Path(temp) / "pages"
            build(dict(rows=[draft]), dict(rows=[draft]), source, [dict(number=10, sentences=[1])], bundle)
            doc = json.loads((bundle / "documents/10.json").read_bytes())
            pub = doc["sentences"][0]["units"]
            self.assertEqual([choice["reading"] for choice in pub[1]["choices"]], ["ダブリュー", "ワット", None])
            base = dict(format="ja-yomi-review-issue-v1", revisions={"10": doc["revision"]})
            approval = dict(op="approve_bulk", doc=10)

            omit = dict(op="reading", doc=10, sentence=1, span=list(celebration["span"]),
                        prior="シチゴサン", reading=None)
            issue = dict(base, submission=str(uuid4()), operations=[omit, approval])
            with patch("apply_yomi_review_issue.request_reviews") as request:
                _, docs = apply(bundle, issue, {}, {}, request=request)
                request.assert_not_called()
            self.assertEqual(docs[10]["state"], "completed")
            unit = docs[10]["sentences"][0]["units"][0]
            self.assertIsNone(unit["reading"])
            self.assertEqual(unit["ruby"], [])
            self.assertEqual(unit["review"], [])

            clear = dict(op="clear", doc=10, sentence=1, span=list(laughter["span"]), prior=None, reading=None)
            issue = dict(base, submission=str(uuid4()), operations=[clear, approval])

            def review(cases):
                key, = cases
                self.assertEqual(cases[key]["surface"], "w")
                self.assertEqual(cases[key]["prior_units"], [dict(surface="w", reading=None)])
                return {key: dict(units=[dict(surface="w", reading=None)], note_ja="笑いを示す表記。")}

            _, docs = apply(bundle, issue, {}, {}, request=review)
            self.assertEqual(docs[10]["state"], "detail")
            row = docs[10]["sentences"][0]
            self.assertEqual(row["detail"][0]["span"], list(laughter["span"]))
            self.assertIsNone(row["units"][1]["reading"])

    def test_watt_is_an_alternative_for_a_single_lowercase_w(self):
        for surface in ("w", "ｗ"):
            with self.subTest(surface=surface):
                unit = updated_unit(surface, None, 0, lambda _: (), {})
                self.assertIsNone(unit["reading"])
                self.assertEqual([c["reading"] for c in unit["choices"]], ["ダブリュー", "ワット", None])
                self.assertEqual(unit["choices"][1]["ruby"], [[0, 1, "ワット"]])
        laughter = updated_unit("ｗw", None, 0, lambda _: (), {})
        self.assertEqual([c["reading"] for c in laughter["choices"]], ["ダブリューダブリュー", None])

    def test_group_marks_select_only_displayed_units(self):
        with TemporaryDirectory() as temp:
            bundle = Path(temp)
            (bundle / "documents").mkdir()
            entry = dict(number=1, state="bulk", revision="r0")
            (bundle / "index.json").write_text(json.dumps(dict(documents=[entry])))
            text = "かぼちゃの種オイル"
            parts = [dict(surface=s, reading=r) for s, r in
                     (("かぼちゃ", "カボチャ"), ("の", "ノ"), ("種", "グサ"), ("オイル", "オイル"))]
            rows, occurrences = [], []
            for sid, prefix in ((7, "この"), (8, "")):
                units = [updated_unit(prefix, "コノ", 0, lambda _: (), {})] if prefix else []
                start = len(prefix)
                original = parts if prefix else [dict(surface="かぼちゃの", reading="カボチャノ"), *parts[2:]]
                for part in original:
                    surface = part["surface"]
                    reading = "タネ" if surface == "種" else part["reading"]
                    units.append(updated_unit(surface, reading, start, lambda _: (), {}))
                    start += len(surface)
                units[-1]["changes"] = ["Boundary correction"]
                rows.append(dict(number=sid, status="draft", text=prefix + text, units=units))
                occurrences.append([sid, len(prefix), start])
            group = dict(surface=text, occurrences=occurrences)
            (bundle / "documents/1.json").write_text(json.dumps(dict(entry, sentences=rows, repeated_expressions=[group])))
            marks = [dict(op="mark_group", doc=1, sentence=sid, span=[a, b], group=text, individual=False,
                          units=parts, marks=[[a, a+4], [a+4, a+5], [a+5, a+6]]) for sid, a, b in occurrences]
            calls = []

            def review(cases):
                calls.extend(cases.values())
                return {k: dict(units=v["prior_units"], note_ja="確認済み。") for k, v in cases.items()}

            def submit(*ops):
                calls.clear()
                issue = dict(format="ja-yomi-review-issue-v1", submission=str(uuid4()), revisions={"1": "r0"},
                             operations=[*ops, dict(op="approve_bulk", doc=1)])
                return apply(bundle, issue, {}, {}, request=review)[1][1]

            result = submit(*marks)
            self.assertEqual([c["surface"] for c in calls], ["かぼちゃの種"])
            self.assertEqual(calls[0]["prior_units"], parts[:3])
            for row, span in zip(result["sentences"], ([2, 8], [0, 6])):
                self.assertEqual([note["span"] for note in row["detail"]], [span])
                self.assertEqual(row["units"][-1]["changes"], ["Boundary correction"])

            # Two separate requests, each shared across the two occurrences. Keep the unmarked reading edit.
            result = submit(*(dict(op, marks=[op["marks"][0], [op["span"][1]-3, op["span"][1]]]) for op in marks))
            self.assertCountEqual([c["surface"] for c in calls], ["かぼちゃ", "オイル"])
            for row in result["sentences"]:
                self.assertEqual(len(row["detail"]), 2)
                self.assertEqual(row["units"][-2]["reading"], "グサ")
            submit(marks[0], dict(marks[1], individual=True))
            self.assertEqual(len(calls), 2)
            submit(*marks, dict(op="mark_kana", doc=1, sentence=7, span=[0, 2], prior="コノ"))
            self.assertCountEqual([c["surface"] for c in calls], ["このかぼちゃの種", "かぼちゃの種"])

            for invalid in (dict(units=None), dict(units=parts[:-1]), dict(marks=[]), dict(marks=[[0, 2]]),
                            dict(marks=[[2, 3]]), dict(marks=[[2, 6], [2, 6]]), dict(marks=[[2, 8]]),
                            dict(marks=[[2, 6.0]])):
                with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                    submit(dict(marks[0], **invalid))
                self.assertEqual(calls, [])

    def test_tentative_group_default_survives_import(self):
        from yomi_repeated_expressions import groups
        rows = []
        for sid, parts in enumerate([[("水戸泉", "ミトイズミ")], [("水戸", "ミト"), ("泉", "イズミ")]], 1):
            units = []
            for s, k in parts:
                units.append(updated_unit(s, k, units[-1]["end"] if units else 0, lambda _: (), {}))
            tentative = dict(spans=[[0, 3]], units=[[u["start"], u["end"], u["surface"]] for u in units])
            rows.append(dict(number=sid, status="boundary_review", text="水戸泉", units=units, tentative_boundary=tentative))
        doc = dict(number=1, state="bulk", revision="r0", sentences=rows)
        doc["repeated_expressions"] = groups(doc, ["水戸泉"])
        self.assertEqual(doc["repeated_expressions"][0]["occurrences"], [[1, 0, 3], [2, 0, 3]])
        with TemporaryDirectory() as temp:
            bundle = Path(temp)
            (bundle / "documents").mkdir()
            (bundle / "documents/1.json").write_text(json.dumps(doc))
            (bundle / "index.json").write_text(json.dumps(dict(documents=[dict(number=1, revision="r0")])))
            change = dict(op="replace_range", doc=1, sentence=2, span=[0, 3], group="水戸泉",
                          individual=False, units=[dict(surface="水戸泉", reading="ミトイズミ")])
            issue = dict(format="ja-yomi-review-issue-v1", submission=str(uuid4()), revisions={"1": "r0"},
                         operations=[change, dict(op="approve_bulk", doc=1)])
            result = apply(bundle, issue, {}, {})[1][1]["sentences"][1]
            self.assertEqual(result["tentative_boundary"]["units"], [[0, 3, "水戸泉"]])
            self.assertEqual(result["units"][0]["reading"], "ミトイズミ")
        rows[1]["tentative_boundary"]["joins"] = [dict(cut=2)]
        self.assertFalse(groups(doc, ["水戸泉"]))

    def test_group_marks_send_complete_ranges_and_allow_detaching_one_occurrence(self):
        with TemporaryDirectory() as temp:
            bundle = Path(temp)
            (bundle / "documents").mkdir()
            (bundle / "index.json").write_text(json.dumps(dict(documents=[dict(number=1, revision="r0")])))
            approval = dict(op="approve_bulk", doc=1)

            def submit(*marks):
                issue = dict(format="ja-yomi-review-issue-v1", submission=str(uuid4()), revisions={"1": "r0"},
                             operations=[*marks, approval])
                _, docs = apply(bundle, issue, {}, {}, request=review)
                return docs[1]

            def review(cases):
                for case in cases.values():
                    self.assertEqual(case["surface"], text)
                    self.assertEqual(case["prior_units"], parts)
                return {key: dict(units=[dict(surface=text, reading="ブイシックス")], note_ja="グループ名。")
                        for key in cases}

            for text in ("V6", "V 6"):
                parts = [dict(surface=c, reading="ブイ" if c == "V" else None) for c in text]
                units = [dict(part, start=i, end=i+1, target=i == 0, choices=[], ruby=[], review=[], changes=[])
                         for i, part in enumerate(parts)]
                occurrences = [[i, 0, len(text)] for i in (1, 2)]
                group = dict(surface=text, occurrences=occurrences)
                doc = dict(number=1, state="bulk", revision="r0", repeated_expressions=[group],
                           sentences=[dict(number=i, status="draft", text=text, units=units) for i in (1, 2)])
                path = bundle / "documents/1.json"
                path.write_text(json.dumps(doc))
                marks = [dict(op="mark_group", doc=1, sentence=sid, span=[a, b], group=text, individual=False)
                         for sid, a, b in occurrences]
                linked = submit(*marks)
                self.assertEqual(linked["state"], "detail")
                self.assertEqual(linked["repeated_expressions"], [group])
                for row in linked["sentences"]:
                    self.assertEqual([note["span"] for note in row["detail"]], [[0, len(text)]])
                    self.assertEqual([u["surface"] for u in row["units"]], [text])
                detached = submit(dict(marks[0], individual=True))
                self.assertNotIn("repeated_expressions", detached)
                self.assertIn("detail", detached["sentences"][0])
                self.assertNotIn("detail", detached["sentences"][1])
                self.assertEqual([u["surface"] for u in detached["sentences"][1]["units"]], list(text))
                for invalid in (dict(span=[0, 1]), dict(group="V"), dict(individual=1), dict(units=parts)):
                    with self.assertRaisesRegex(ValueError, "repeated expression"):
                        submit(dict(marks[0], **invalid))
                path.write_text(json.dumps(dict(doc, state="completed")))
                with self.assertRaisesRegex(ValueError, "repeated expression"):
                    submit(marks[0])

    @patch("apply_yomi_review_issue.APIQueryCache")
    @patch("apply_yomi_review_issue.search")
    @patch("apply_yomi_review_issue.chat_query")
    def test_group_review_shares_search_only_for_exact_linked_marks_in_one_document(self, query, search, _):
        def propose(cache, body, parse, *, validation_retries):
            self.assertEqual(validation_retries, 0)
            cases = json.loads(body["messages"][-1]["content"])
            answers = {}
            for key, case in cases.items():
                units = [dict(surface="宙", reading="チュウ"), dict(surface="港", reading="コウ")]
                if case["surface"] == "宙港だ":
                    units.append(dict(surface="だ", reading="ダ"))
                answers[key] = dict(units=units, note_ja="暫定。", search_lead=case["surface"])
            return answers, False

        def lookup(payload, cache, **kwargs):
            reading = "チュウコウダ" if payload["search_lead"] == "宙港だ" else "チュウコウ"
            return dict(reading=reading, search_count=1, findings_ja=f"出典{search.call_count}",
                        citations=[dict(url=f"https://example.org/{search.call_count}")])

        query.side_effect = propose
        search.side_effect = lookup
        with TemporaryDirectory() as temp:
            bundle = Path(temp) / "pages"
            (bundle / "documents").mkdir(parents=True)
            entries, operations = [], []
            # Nine linked marks cross the normal eight-case request limit.
            for number, ids in ((1, range(1, 12)), (2, (12, 13))):
                entry = dict(number=number, revision="r0", state="bulk")
                entries.append(entry)
                rows, occurrences = [], []
                for sid in ids:
                    prefix, reading = ("ここが", "ココガ") if sid % 2 else ("あそこが", "アソコガ")
                    start, end = len(prefix), len(prefix) + 2
                    units = [dict(surface=s, reading=r, start=a, end=b, target=s == "宙港",
                                  choices=[], ruby=[], review=[], changes=[])
                             for s, r, a, b in ((prefix, reading, 0, start), ("宙港", "ソラミナト", start, end),
                                                ("だ", "ダ", end, end + 1))]
                    rows.append(dict(number=sid, status="draft", text=prefix + "宙港だ", units=units))
                    occurrences.append([sid, start, end])
                    operations.append(dict(op="mark_group", doc=number, sentence=sid, span=[start, end],
                                           group="宙港", individual=sid == 10))
                    if sid == 11:
                        operations.append(dict(op="mark_kana", doc=number, sentence=sid, span=[end, end + 1], prior="ダ"))
                operations.append(dict(op="approve_bulk", doc=number))
                group = dict(surface="宙港", occurrences=occurrences)
                doc = dict(entry, sentences=rows, repeated_expressions=[group])
                (bundle / f"documents/{number}.json").write_text(json.dumps(doc))
            (bundle / "index.json").write_text(json.dumps(dict(documents=entries)))
            issue = dict(format="ja-yomi-review-issue-v1", submission=str(uuid4()), revisions={"1": "r0", "2": "r0"},
                         operations=operations)
            state = {}
            index, docs = apply(bundle, issue, {}, state)
            self.assertEqual(search.call_count, 4)
            self.assertEqual(sum(len(json.loads(call.args[1]["messages"][-1]["content"]))
                                 for call in query.call_args_list), 4)
            notes = {}
            for doc in docs.values():
                for row in doc["sentences"]:
                    sid = row["number"]
                    start = row["text"].index("宙港")
                    note, = row["detail"]
                    evidence, = row["search_evidence"]
                    self.assertEqual(note["span"], [start, start + (3 if sid == 11 else 2)])
                    self.assertEqual(evidence["span"], note["span"])
                    self.assertEqual(evidence["sources"], note["sources"])
                    self.assertEqual(evidence["note_ja"], note["note_ja"])
                    self.assertEqual([(u["start"], u["surface"], u["reading"]) for u in row["units"][1:3]],
                                     [(start, "宙", "チュウ"), (start + 1, "港", "コウ")])
                    notes[sid] = note["note_ja"]
            self.assertEqual({notes[i] for i in range(1, 10)}, {notes[1]})
            self.assertEqual(notes[12], notes[13])
            self.assertEqual(len(set(notes.values())), 4)

            next_bundle = Path(temp) / "next"
            write_bundle(bundle, next_bundle, index, docs)
            search.reset_mock()
            followups = [dict(op="review_comment", doc=1, sentence=i, comment=f"確認{i}") for i in (1, 2)]
            comment_issue = dict(issue, submission=str(uuid4()), revisions={"1": docs[1]["revision"]},
                                 operations=[*followups, dict(op="approve_details", doc=1)])
            apply(next_bundle, comment_issue, {}, state)
            self.assertCountEqual([call.args[0]["reviewer_comment"] for call in search.call_args_list], ["確認1", "確認2"])

    def test_kana_marks_open_one_range_and_register_the_final_join(self):
        self.check_marked_range_registration(
            [dict(surface="またして", reading="マタシテ"), dict(surface="も", reading="モ")],
            ["mark_kana", "mark_kana"], "マタシテモ", "副詞")

    def test_number_mark_and_cleared_ruby_open_one_range_and_register_the_final_join(self):
        self.check_marked_range_registration(
            [dict(surface="100", reading=None), dict(surface="均", reading="キン")],
            ["mark_number", "clear"], "ヒャッキン", "普通名詞")

    def test_symbol_mark_and_cleared_ruby_open_one_range_in_both_queues(self):
        for initial_state in ("bulk", "completed"):
            with self.subTest(state=initial_state):
                self.check_marked_range_registration(
                    [dict(surface="＋", reading=None), dict(surface="β", reading="ベータ")],
                    ["mark_symbol", "clear"], "プラスベータ", "普通名詞", initial_state=initial_state)

    def check_marked_range_registration(self, parts, actions, reading, pos, *, initial_state="bulk"):
        with TemporaryDirectory() as temp:
            bundle = Path(temp) / "pages"
            lexicon = Path(temp) / "reviewed.json"
            lexicon.write_text("[]", encoding="utf-8")
            (bundle / "documents").mkdir(parents=True)
            text = "".join(part["surface"] for part in parts)
            cut = len(parts[0]["surface"])
            units = [dict(part, start=a, end=b, target=action == "clear",
                          choices=[], ruby=[], review=[], changes=[])
                     for part, action, (a, b) in zip(parts, actions, ((0, cut), (cut, len(text))), strict=True)]
            doc = dict(number=10, state=initial_state, revision="r0",
                       sentences=[dict(number=1, status="draft", text=text, units=units)])
            (bundle / "documents/10.json").write_text(json.dumps(doc))
            (bundle / "index.json").write_text(json.dumps(dict(documents=[dict(number=10, revision="r0", state=initial_state)])))

            def issue(revision, operations):
                return dict(format="ja-yomi-review-issue-v1", submission=str(uuid4()),
                            revisions={"10": revision}, operations=operations)

            def review(cases):
                key, = cases
                self.assertEqual(cases[key]["surface"], text)
                self.assertEqual(cases[key]["prior_units"], parts)
                return {key: dict(units=parts, note_ja="区切りを確認しました。")}

            state = {}
            marks = [dict(op=action, doc=10, sentence=1, span=[u["start"], u["end"]], prior=u["reading"])
                     for action, u in zip(actions, units, strict=True)]
            if initial_state == "bulk":
                marks.append(dict(op="approve_bulk", doc=10))
            index, updated = apply(bundle, issue("r0", marks), {}, state, request=review, lexicon=lexicon)
            detail = updated[10]
            self.assertEqual(detail["state"], "detail")
            detail_row, = detail["sentences"]
            self.assertEqual(detail_row["detail"][0]["span"], [0, len(text)])
            self.assertEqual(detail_row["units"][0]["reading"], parts[0]["reading"])
            next_bundle = Path(temp) / "next"
            write_bundle(bundle, next_bundle, index, updated)
            replacement = dict(op="replace_range", doc=10, sentence=1, span=[0, len(text)],
                               units=[dict(surface=text, reading=reading)])
            approve = dict(op="approve_details", doc=10)
            bad = issue(detail["revision"], [dict(replacement, register=[[0, cut]]), approve])
            with self.assertRaisesRegex(ValueError, "must match a unit"):
                apply(next_bundle, bad, {}, deepcopy(state), lexicon=lexicon)
            submitted = issue(detail["revision"], [dict(replacement, register=[[0, len(text)]]), approve])
            deferred = deepcopy(state)
            with patch("apply_yomi_review_issue.classify_dictionary_candidates") as classify:
                _, completed = apply(next_bundle, submitted, {}, deferred, lexicon=lexicon, defer_dictionary=True)
            classify.assert_not_called()
            self.assertEqual(completed[10]["state"], "completed")
            receipt = deferred["submissions"][submitted["submission"]]
            self.assertEqual(receipt["dictionary_requests"], [[10, 1, 0, len(text), text, reading]])
            decision = dict(pos=pos, lemma=text, reading=reading, reason="文中で一語として使用。")
            with patch("apply_yomi_review_issue.classify_dictionary_candidates", return_value=({"1": decision}, {})) as classify:
                _, completed = apply(next_bundle, submitted, {}, state, lexicon=lexicon)
            classify.assert_called_once()
            final = completed[10]["sentences"][0]
            self.assertEqual(completed[10]["state"], "completed")
            self.assertEqual([u["surface"] for u in final["units"]], [text])
            self.assertEqual(final["dictionary"][0]["kind"], "registered")
            if actions[0] in {"mark_number", "mark_symbol"}:
                self.assertEqual(final["units"][0]["ruby"], ((0, len(text), reading),))
            receipt = state["submissions"][submitted["submission"]]
            form, = receipt["dictionary_entries"]
            self.assertEqual((form["surface"], form["reading"], form["sudachi"]["pos"][0]),
                             (text, reading, {"普通名詞": "名詞"}.get(pos, pos)))

    def test_reading_split_suggestions_require_exact_dictionary_parts(self):
        dictionary = annotation_dictionary()
        lookup = lambda surface: dictionary_readings(surface, dictionary)
        for surface, kana, parts in (
            ("年生", "ネンウマレ", [("年", "ネン"), ("生", "ウマレ")]),
            ("間中", "アイダジュウ", [("間", "アイダ"), ("中", "ジュウ")]),
            ("分位", "フンクライ", [("分", "フン"), ("位", "クライ")]),
        ):
            with self.subTest(surface=surface):
                suggestion, = reading_split_suggestions(surface, kana, lookup, dictionary)
                self.assertEqual([(u["surface"], u["reading"]) for u in suggestion["units"]], parts)
                for unit in suggestion["units"]:
                    self.assertEqual(unit["choices"][0],
                                     dict(reading=unit["reading"], ruby=((0, 1, unit["reading"]),)))
        self.assertFalse(reading_split_suggestions("年生", "ネンセイ", lookup, dictionary))
        self.assertFalse(reading_split_suggestions("間中", "アイダジュウマ", lookup, dictionary))
        self.assertFalse(reading_split_suggestions("施術", "セジュツ", lookup, dictionary))
        self.assertTrue(reading_split_suggestions("櫻坂", "サクラザカ", lookup, dictionary))
        self.assertFalse(reading_split_suggestions("分位", "ブンイ", lookup, dictionary))

    def test_decompositions_skip_processed_names_and_only_unchanged_joins(self):
        names = processed_name_spans(dict(rows=[dict(number=1, text="鮫島和也")], name_readings=[
            dict(numbers=["1"], names={"鮫島和也": dict(lines=["1"], parts=["鮫島", "和也"],
                                                     readings=["サメジマ", ""], lookup={})})]))
        def unit(start, word, kana):
            return dict(start=start, end=start + len(word), surface=word, reading=kana, target=True)

        units = [unit(0, "鮫島", "サメジマ"), unit(2, "和也", "カズヤ"), unit(4, "見て", "ミテ"),
                 unit(6, "行って", "イッテ"), unit(9, "分位", "フンクライ")]
        units[0]["split_suggestions"] = [dict(kind="dictionary_candidate")]
        doc = dict(sentences=[dict(number=1, restorable=dict(units=units))])
        queries = []
        add_dictionary_decompositions(doc, lambda word, kana: queries.append(word) or [], names,
                                      {1: {(4, 6, "見て"): "ミテ", (6, 9, "行って"): "オコナッテ"}})
        self.assertEqual(queries, ["行って", "分位"])
        self.assertEqual(units[0]["split_suggestions"], [dict(kind="dictionary_candidate")])

    def test_dictionary_paths_cover_all_supported_cuts(self):
        dictionary = annotation_dictionary()
        terms = {"甲": ["コウ"], "乙": ["オツ"], "丙": ["ヘイ"], "甲乙": ["コウオツ"], "乙丙": ["オツヘイ"]}
        def paths():
            return [[part["surface"] for part in option["units"]] for option in
                    reading_split_suggestions("甲乙丙", "コウオツヘイ", lambda s: terms.get(s, []), dictionary)]
        self.assertEqual(paths(), [["甲", "乙", "丙"]])
        del terms["乙"]
        self.assertCountEqual(paths(), [["甲乙", "丙"], ["甲", "乙丙"]])

    def test_explicit_reading_split_applies_only_to_its_selected_occurrence(self):
        text = "読んでいる間中、考えている間中。"
        dictionary = annotation_dictionary()
        lookup = lambda s: dictionary_readings(s, dictionary)
        tokenize = dictionary.create()
        raw = tokenize.tokenize(text, SplitMode.B)
        baseline = prepare_annotation(text, lambda _: raw)
        baseline["sudachi_meta"] = sudachi_baseline_metadata(text, raw, tokenize)
        _, units = reading_view(baseline, baseline["units"])
        for unit in units:
            if "number" in unit:
                attach_reading(unit, {"読んでいる": "ヨンデイル", "考えている": "カンガエテイル",
                                      "間中": "アイダジュウ"}.get(unit["surface"]))
        row = dict(number=1, text=text, status="draft", units=units, sudachi_baseline=baseline)
        project_drafts([row])
        report = dict(rows=[row])
        with TemporaryDirectory() as temporary:
            bundle = Path(temporary) / "pages"
            build(report, report, dict(rows=[dict(number=1, text=text, status="ready_for_reading")]),
                  [dict(number=1, sentences=[1])], bundle)
            doc = json.loads((bundle / "documents/1.json").read_bytes())
            a = text.index("間中")
            issue = dict(format="ja-yomi-review-issue-v1", submission=str(uuid4()), revisions={"1": doc["revision"]},
                         operations=[dict(op="split_reading", doc=1, sentence=1, span=[a, a + 2], choice=0),
                                     dict(op="reading", doc=1, sentence=1, span=[a, a + 1],
                                          prior="アイダ", reading="カン")])
            _, updated = apply(bundle, issue, {}, {})
        units = updated[1]["sentences"][0]["units"]
        self.assertEqual("".join(unit["surface"] for unit in units), text)
        self.assertEqual([(u["surface"], u["reading"]) for u in units if u["surface"] in {"間", "中", "間中"}],
                         [("間", "カン"), ("中", "ジュウ"), ("間中", "アイダジュウ")])

    def test_bulk_kana_boundary_requires_an_explicit_choice_and_preserves_reading(self):
        text = "説明はいりません。次の部屋にはいります。技術はいりません。"
        tokenize = sudachi_b(reviewed=True)
        baseline = prepare_annotation(text, tokenize)
        _, units = reading_view(baseline, baseline["units"])
        for unit in units:
            if "number" in unit:
                attach_reading(unit, {"説明": "セツメイ", "次": "ツギ", "部屋": "ヘヤ",
                                      "技術": "ギジュツ"}[unit["surface"]])
        row = dict(number=1, text=text, status="draft", units=units, sudachi_baseline=baseline)
        project_drafts([row])
        report = dict(rows=[row])

        def screen(cache, model, numbered, prompt, validate):
            self.assertEqual([case["proposed"] for case in numbered.values()], ["入りません", "入ります", "入りません"])
            answers = dict(zip(numbered, ["UNSURE", "YES", "NO"], strict=True))
            return answers, [], []

        resolve_kana_boundaries(report, screen=screen)
        with TemporaryDirectory() as temporary:
            bundle = Path(temporary) / "pages"
            build(report, report, dict(rows=[dict(number=1, text=text, status="ready_for_reading")]),
                  [dict(number=1, sentences=[1])], bundle)
            doc = json.loads((bundle / "documents/1.json").read_bytes())
            published = doc["sentences"][0]["units"]
            for surface in ("はいりません", "はいります"):
                unit = next(unit for unit in published if unit["surface"] == surface)
                suggestion, = unit["split_suggestions"]
                self.assertEqual(suggestion["kind"], "kana_boundary")
                self.assertEqual([part["surface"] for part in suggestion["units"]], ["は", surface[1:]])
            start = text.index("はいりません")
            self.assertTrue(next(unit for unit in published if unit["start"] == start)["split_suggestions"][0]["required"])
            self.assertEqual([unit["surface"] for unit in published if unit["start"] > text.index("技術")],
                             ["は", "いりません", "。"])
            approval = dict(op="approve_bulk", doc=1)
            operation = dict(doc=1, sentence=1, span=[start, start + len("はいりません")], choice=0)
            issue = dict(format="ja-yomi-review-issue-v1", submission=str(uuid4()), revisions={"1": doc["revision"]},
                         operations=[dict(op="split_reading", **operation), approval])
            with self.assertRaisesRegex(ValueError, "unresolved kana boundary"):
                apply(bundle, dict(issue, operations=[approval]), {}, {})
            _, kept = apply(bundle, dict(issue, operations=[dict(op="keep_kana_boundary", **operation), approval]), {}, {})
            kept_unit = next(unit for unit in kept[1]["sentences"][0]["units"] if unit["start"] == start)
            self.assertEqual(kept_unit["surface"], "はいりません")
            self.assertFalse(kept_unit["split_suggestions"][0]["required"])
            _, updated = apply(bundle, issue, {}, {})
        self.assertEqual(updated[1]["state"], "completed")
        final = updated[1]["sentences"][0]["units"]
        self.assertEqual("".join(unit["surface"] for unit in final), text)
        self.assertEqual([unit["surface"] for unit in final if unit["start"] >= start][:2], ["は", "いりません"])
        self.assertEqual([unit["reading"] for unit in final if unit["start"] >= start][:2], ["ハ", "イリマセン"])
        self.assertTrue(any(unit["surface"] == "はいります" for unit in final))

    @patch("yomi_reading_review.search")
    @patch("yomi_reading_review.triage_batch")
    @patch("yomi_reading_review.APIQueryCache")
    def test_place_value_ruby_and_quantity_search_survive_publication(self, _, triage, search):
        text = "三千年"
        raw = prepare_fixed_annotation(text)
        _, units = reading_view(raw, raw["units"])
        self.assertEqual([u["surface"] for u in units], [text])
        attach_reading(units[0], "サンゼンネン?")
        triage.return_value = {"1.1": dict(decision="SEARCH", reading=None, search="reading")}, {}
        search.return_value = dict(reading="サンゼンネン", search_count=1, findings_ja="年数を確認。",
                                   citations=[dict(url="https://example.com/")])
        documents = dict(documents=[dict(text=text, sentences=[dict(number=1, start=0, end=3)])])
        example = prepare_fixed_annotation("二十三万三千五百六十七")
        view, parts = reading_view(example, example["units"])
        self.assertEqual(view, "[1:二十] [2:三] [3:万] [4:三千] [5:五百] [6:六十] [7:七]")
        for part, kana in zip(parts, "ニジュウ サン マン サンゼン ゴヒャク ロクジュウ ナナ".split(), strict=True):
            attach_reading(part, kana)
        rows = [dict(number=i, text=p["text"], status="draft", units=u, sudachi_baseline=p)
                for i, (p, u) in enumerate(((raw, units), (example, parts)), 1)]
        project_drafts(rows)
        drafts = dict(rows=rows)
        reviewed = run(drafts, {"pairs": []}, documents)
        with TemporaryDirectory() as tmp:
            output = Path(tmp) / "pages"
            source = dict(rows=[dict(r, status="ready_for_reading") for r in rows])
            build(reviewed, drafts, source, [dict(number=1, sentences=[1, 2])], output)
            first, second = json.loads((output / "documents/1.json").read_bytes())["sentences"]
        self.assertEqual([(u["surface"], u["ruby"]) for u in first["units"]],
                         [("三千", [[0, 2, "サンゼン"]]), ("年", [[0, 1, "ネン"]])])
        self.assertEqual(first["search_evidence"][0]["span"], [0, 3])
        self.assertTrue(all(u["target"] and u["ruby"] for u in first["units"] + second["units"]))

    @patch("yomi_reading_review.APIQueryCache")
    def test_numeric_postprocessing_is_part_of_the_editor_baseline(self, _):
        tokenize = sudachi_b(reviewed=True)
        rows, sources = [], []
        for number, (text, readings) in enumerate((
            ("7日。", {"7日": "ナノカ"}),
            ("１日。", {"１日": "イチニチ"}),
            ("１日。", {"１日": "ツイタチ"}),
            ("23万円。", {"万": "マン", "円": "エン"}),
            ("1度。", {"度": "ド"}),
            ("21stシーズン。", {"21st": "トゥエンティーファースト"}),
            ("3D画像。", {"3D": "スリーディー", "画像": "ガゾウ"}),
            ("２万７１９１件。", {"万": "マン", "件": "ケン"}),
            ("1億2万3円。", {"億": "オク", "万": "マン", "円": "エン"}),
        ), 1):
            raw = tokenize(text)
            prepared = prepare_annotation(text, lambda _: raw)
            prepared["sudachi_meta"] = [dict(reading=token.reading_form(), user_dictionary=token.dictionary_id() > 0)
                                         for token in raw]
            _, units = reading_view(prepared, prepared["units"])
            for unit in units:
                if "number" in unit:
                    attach_reading(unit, readings[unit["surface"]])
            rows.append(dict(number=number, text=text, status="draft", units=units, sudachi_baseline=prepared))
            sources.append(dict(number=number, text=text, status="ready_for_reading"))
        project_drafts(rows)
        draft = dict(rows=rows)
        reviewed = run(draft, {"pairs": []}, {"documents": []})
        proposal = dict(status="proposed", surface="度", reading="ド", answer=dict(lemma="度", reading="ド"),
                        evidence=[dict(number=5, span=[1, 2]), dict(number=6, span=[1, 2])])

        with TemporaryDirectory() as temporary:
            output = Path(temporary) / "pages"
            build(reviewed, draft, dict(rows=sources), [dict(number=1, sentences=list(range(1, len(rows) + 1)))],
                  output, dictionary_candidates=dict(candidates={"1": proposal}))
            lines = json.loads((output / "documents/1.json").read_bytes())["sentences"]

        self.assertEqual([(unit["surface"], unit["reading"], unit["ruby"]) for unit in lines[1]["units"][:2]],
                         [("１", None, []), ("日", "ニチ", [[0, 1, "ニチ"]])])
        self.assertEqual(lines[2]["units"][0]["surface"], "１日")
        self.assertEqual(lines[4]["dictionary"], [
            dict(kind="proposed", span=[1, 2], surface="度", lemma="度", reading="ド")])
        self.assertNotIn("dictionary", lines[5])
        self.assertNotIn("dictionary", lines[6])
        with TemporaryDirectory() as temporary:
            output = Path(temporary) / "pages"
            lexicon = Path(temporary) / "reviewed.json"
            registration = dict(surface="3D", reading="スリーディー",
                                sudachi=dict(pos=["名詞", "普通名詞", "一般", "*", "*", "*"]),
                                registration_history=[dict(action="registered", issue=9)])
            lexicon.write_text(json.dumps([registration]), encoding="utf-8")
            with patch("build_yomi_pages.REVIEWED", lexicon):
                build(reviewed, draft, dict(rows=sources),
                      [dict(number=1, sentences=list(range(1, len(rows) + 1)))], output)
            registered = json.loads((output / "documents/1.json").read_bytes())["sentences"][6]
        self.assertEqual(registered["dictionary"], [
            dict(kind="registered", span=[0, 2], surface="3D", reading="スリーディー", review_registered=True)])
        self.assertEqual([(unit["surface"], unit["reading"], unit["ruby"]) for unit in lines[7]["units"][:4]],
                         [("２", None, []), ("万", "マン", [[0, 1, "マン"]]), ("７１９１", None, []),
                          ("件", "ケン", [[0, 1, "ケン"]])])
        self.assertFalse([change for line in lines for unit in line["units"] for change in unit["changes"]])

    def test_prepared_alphabet_readings_control_highlights(self):
        text = "Mを5tと10 mで比較し、Vで表す。"
        prepared = prepare_annotation(text, sudachi_b(reviewed=True))
        _, units = reading_view(prepared, prepared["units"])
        readings = {"比較": "ヒカク", "表す": "アラワス", "V": "ヴィー"}
        for unit in units:
            if "number" in unit:
                attach_reading(unit, readings.get(unit["surface"], unit.get("prepared_reading")))
        row = dict(number=1, text=text, status="draft", units=units, sudachi_baseline=prepared)
        project_drafts([row])
        report = dict(rows=[row])
        with TemporaryDirectory() as temporary:
            output = Path(temporary) / "pages"
            build(report, report, dict(rows=[dict(number=1, text=text, status="ready_for_reading")]),
                  [dict(number=1, sentences=[1])], output)
            visible, = json.loads((output / "documents/1.json").read_bytes())["sentences"]
        highlights = {u["surface"]: u["changes"] for u in visible["units"]}
        self.assertEqual([highlights[s] for s in ("M", "t", "m")], [[], [], []])
        self.assertEqual(highlights["V"], ["辞書にない英字の読み"])

    def test_counter_review_tracks_distinct_readings_even_on_cache_hits(self):
        from yomi_arabic_counter_review import FIRST_ARABIC_COUNTER
        tokenizer = annotation_dictionary().create()
        for text, surface, draft, cached, kind, label in (
            ("会社。", "会社", "カイシャ", "ガイシャ", "COMPOUND", "Rendaku checked by Astra"),
            ("７，０５０万本。", "本", "ボン", "ポン", "COUNTER", FIRST_ARABIC_COUNTER),
        ):
            with self.subTest(kind=kind), TemporaryDirectory() as temp:
                tokens = tokenizer.tokenize(text, SplitMode.B)
                prepared = prepare_annotation(text, lambda _: tokens)
                prepared["sudachi_meta"] = sudachi_baseline_metadata(text, tokens, tokenizer)
                _, units = reading_view(prepared, prepared["units"])
                for unit in units:
                    if "number" in unit:
                        attach_reading(unit, draft if unit["surface"] == surface else "マン")
                target = next(unit for unit in units if unit["surface"] == surface)
                original = [dict(number=n, text=text, status="draft", units=deepcopy(units), sudachi_baseline=prepared)
                            for n in (1, 2)]
                project_drafts(original)
                pairs = [dict(number=n, id=f"{n}.{target['number']}", span=target["span"], surface=surface, draft=draft,
                              compound=kind, astra_source=origin, voicing=dict(accepted_reading=kana))
                         for n, origin, kana in ((1, "fresh", draft), (2, "compound_cache", cached))]
                with patch("yomi_reading_review.APIQueryCache"):
                    result = run(dict(rows=original), dict(pairs=pairs), dict(documents=[]))
                source = dict(rows=[dict(number=n, text=text, status="ready_for_reading") for n in (1, 2)])
                output = Path(temp) / "pages"
                build(result, dict(rows=original), source, [dict(number=1, sentences=[1, 2])], output)
                first, second = [next(unit for unit in row["units"] if unit["surface"] == surface)
                                 for row in json.loads((output / "documents/1.json").read_bytes())["sentences"]]
                self.assertIn(label, first["changes"])
                self.assertEqual(second["reading"], cached)
                self.assertEqual(second["changes"], [label] if kind == "COUNTER" else [])

    def test_first_published_rendaku_ignores_cache_origin_and_skipped_rows(self):
        def example(number, reading, origin, status="draft", *, counter=False, changes=(), tail="。"):
            text = "糞会社" + tail
            public = dict(number=number, text=text, status=status, units=[
                dict(start=0, end=1, surface="糞", reading="クソ", changes=[]),
                dict(start=1, end=3, surface="会社", reading=reading, changes=list(changes)),
            ])
            reviewed = dict(number=number, text=text, units=[
                dict(span=[0, 1], surface="糞"),
                dict(span=[1, 3], surface="会社", rendaku=dict(reading=reading, source=origin, counter=counter)),
            ])
            return public, reviewed

        rows, receipts = zip(
            example(1, "ガイシャ", "compound_cache", "skip_source"),
            example(2, "ガイシャ", "compound_cache"),
            example(3, "ガイシャ", "fresh", changes=("Rendaku checked by Astra", "Boundary correction")),
            example(4, "カイシャ", "request_cache"),
            example(5, "ガイシャ", "fresh", counter=True, changes=("Counter checked by Astra",)),
            example(6, "ガイシャ", "compound_cache", tail="説明会です。"),
            example(7, "ガイシャ", "compound_cache", tail="説明会でした。"),
            strict=True,
        )
        seen = set()
        doc = dict(sentences=rows)
        report = dict(rows=receipts)
        self.assertTrue(mark_first_rendaku_reviews(doc, report, seen))
        self.assertEqual([r["units"][-1]["changes"] for r in rows], [
            [], [FIRST_RENDAKU_REVIEW], ["Boundary correction"], [FIRST_RENDAKU_REVIEW],
            ["Counter checked by Astra"], [FIRST_RENDAKU_REVIEW], [],
        ])
        self.assertEqual(len(seen), 3)
        self.assertFalse(mark_first_rendaku_reviews(doc, report, seen))

    def test_kabushiki_gaisha_first_review_ignores_company_name(self):
        rows, receipts = [], []
        for n, tail in enumerate(("で", "三協に", "東京會舘の"), 1):
            text = "株式会社" + tail
            rows.append(dict(number=n, text=text, status="draft", units=[
                dict(start=0, end=2, surface="株式"),
                dict(start=2, end=4, surface="会社", reading="ガイシャ", changes=[])]))
            receipts.append(dict(number=n, text=text, units=[
                dict(span=[0, 2], surface="株式"),
                dict(span=[2, 4], surface="会社", rendaku=dict(reading="ガイシャ"))]))
        mark_first_rendaku_reviews(dict(sentences=rows), dict(rows=receipts), set())
        self.assertEqual([r["units"][1]["changes"] for r in rows], [[FIRST_RENDAKU_REVIEW], [], []])

    def test_first_kanji_counter_review_uses_both_readings_and_leaves_shina_exempt(self):
        def example(number, counter, left, right, origin, status="draft"):
            text = "十" + counter
            units = [dict(start=i, end=i + 1, surface=surface, reading=kana,
                          changes=["Counter checked by Astra", "Reading differs from prepared Sudachi"],
                          review=["separate_review"] if i == 0 else [])
                     for i, (surface, kana) in enumerate(zip(text, (left, right), strict=True))]
            receipt = dict(number=number, text=text, units=[
                dict(span=[u["start"], u["end"]], surface=u["surface"], reading=u["reading"],
                     rendaku=dict(source=origin, reading=u["reading"], counter=True)) for u in units])
            return dict(number=number, text=text, status=status, units=units), receipt

        rows, receipts = zip(
            example(1, "個", "ジュッ", "コ", "compound_cache", "skip_source"),
            example(2, "個", "ジュッ", "コ", "compound_cache"),
            example(3, "個", "ジュッ", "コ", "fresh"),
            example(4, "個", "ジッ", "コ", "request_cache"),
            example(5, "品", "ジュッ", "ピン", "fresh"),
            example(6, "品", "ジュッ", "ピン", "fresh"),
            strict=True,
        )
        rows[2]["units"][1]["changes"].append("Boundary correction")
        seen = {}
        doc = dict(number=7, state="bulk", sentences=rows)
        self.assertTrue(mark_first_kanji_counter_reviews(doc, seen, dict(rows=receipts)))
        self.assertEqual([[u["changes"] for u in row["units"]] for row in rows[1:]], [
            [[FIRST_KANJI_COUNTER_REVIEW], [FIRST_KANJI_COUNTER_REVIEW]],
            [[], ["Boundary correction"]],
            [[FIRST_KANJI_COUNTER_REVIEW], [FIRST_KANJI_COUNTER_REVIEW]],
            [["Counter checked by Astra"], ["Counter checked by Astra"]],
            [["Counter checked by Astra"], ["Counter checked by Astra"]],
        ])
        self.assertEqual(rows[2]["units"][0]["review"], ["separate_review"])
        self.assertEqual(len(seen), 2)
        self.assertFalse(mark_first_kanji_counter_reviews(doc, seen))
        # A bundle may have marked its local first occurrence before publication.
        duplicate = dict(doc, number=8, sentences=[deepcopy(rows[1])])
        self.assertTrue(mark_first_kanji_counter_reviews(duplicate, seen))
        self.assertEqual([u["changes"] for u in duplicate["sentences"][0]["units"]], [[], []])

    def test_pages_offer_prepared_join_reading_alongside_api_reading(self):
        text = "自分の心を観ずして、他人に求めてはならない。"
        tokenizer = annotation_dictionary().create()
        raw = tokenizer.tokenize(text, SplitMode.B)
        baseline = prepare_annotation(text, lambda _: raw)
        baseline["sudachi_meta"] = sudachi_baseline_metadata(text, raw, tokenizer)
        _, units = reading_view(baseline, baseline["units"])
        reading = {"自分": "ジブン", "心": "ココロ", "観ず": "カンズ", "他人": "タニン", "求めて": "モトメテ"}
        for unit in units:
            if "number" in unit:
                attach_reading(unit, reading.get(unit["surface"]))
        row = dict(number=1, text=text, status="draft", units=units, sudachi_baseline=baseline)
        project_drafts([row])
        report = dict(rows=[row])
        with TemporaryDirectory() as temporary:
            output = Path(temporary) / "pages"
            build(report, report, dict(rows=[dict(number=1, text=text, status="ready_for_reading")]),
                  [dict(number=1, sentences=[1])], output)
            visible, = json.loads((output / "documents/1.json").read_bytes())["sentences"]
        unit = next(u for u in visible["units"] if u["surface"] == "観ず")
        self.assertEqual(unit["reading"], "カンズ")
        self.assertEqual(unit["choices"], [
            dict(reading="カンズ", ruby=[[0, 1, "カン"]]),
            dict(reading="ミズ", ruby=[[0, 1, "ミ"]]),
        ])

    def test_pages_keep_reading_choices_when_sol_marks_a_pair_as_separate(self):
        text = "青い箱。"
        prepared = prepare_annotation(text, sudachi_b(reviewed=True))
        _, units = reading_view(prepared, prepared["units"])
        readings = {"青い": "アオイ", "箱": "ハコ"}
        for unit in units:
            if "number" in unit:
                attach_reading(unit, readings[unit["surface"]])
        box = next(unit for unit in units if unit["surface"] == "箱")
        original = [dict(number=n, text=text, status="draft", units=deepcopy(units)) for n in (1, 2)]
        project_drafts(original)
        verdict = dict(number=1, id=f"1.{box['number']}", span=box["span"], surface="箱",
                       draft="ハコ", compound="SEPARATE")
        with patch("yomi_reading_review.APIQueryCache"):
            result = run(dict(rows=original), dict(pairs=[verdict]), dict(documents=[]))
        source = dict(rows=[dict(number=n, text=text, units=prepared["units"], status="ready_for_reading")
                            for n in (1, 2)])
        with TemporaryDirectory() as temp:
            output = Path(temp) / "pages"
            build(result, dict(rows=original), source, [dict(number=1, sentences=[1, 2])], output)
            separate, unchecked = [next(unit for unit in row["units"] if unit["surface"] == "箱")
                                   for row in json.loads((output / "documents/1.json").read_bytes())["sentences"]]
        self.assertTrue(separate.pop("rendaku_separate"))
        self.assertEqual(separate, unchecked)
        self.assertGreaterEqual({choice["reading"] for choice in separate["choices"]}, {"ハコ", "バコ"})

    def test_unskip_records_a_sentence_change_without_changing_its_reading(self):
        row = dict(number=1, text="A", status="skip_alphabet", restorable=dict(status="draft", units=[
            dict(start=0, end=1, surface="A", reading="エー", target=True, ruby=[[0, 1, "エー"]],
                 choices=[], changes=[], review=[]),
        ]))
        with TemporaryDirectory() as temporary:
            bundle = Path(temporary)
            (bundle / "documents").mkdir()
            (bundle / "index.json").write_text(json.dumps(dict(documents=[dict(number=1, revision="r")])))
            (bundle / "documents/1.json").write_text(json.dumps(dict(number=1, state="bulk", sentences=[row])))
            issue = dict(format="ja-yomi-review-issue-v1", submission=str(uuid4()), revisions={"1": "r"},
                         operations=[dict(op="unskip", doc=1, sentence=1)])
            _, updated = apply(bundle, issue, {}, {})
        restored, = updated[1]["sentences"]
        self.assertEqual(restored, dict(number=1, text="A", status="draft", units=row["restorable"]["units"],
                                        unskipped=True))

    def test_unskip_restores_search_notes_and_activates_only_the_restored_dictionary_vote(self):
        surface, reading = "四文屋", "シモンヤ"
        text = "山田" + surface
        units = [dict(number=1, span=[0, 2], surface="山田", reading="ヤマダ", method="verified_name"),
                 dict(number=2, span=[2, 5], surface=surface, reading=reading)]
        draft = dict(number=1, text=text, status="draft", units=units,
                     ruby=[dict(span=u["span"], reading=u["reading"]) for u in units])
        drafts = dict(rows=[draft], name_readings=[dict(numbers=["1"], names={
            "山田": dict(lines=["1"], decision="KNOWN", parts=["山田"], readings=["ヤマダ"])})])
        skipped = dict(number=1, text=text, status="skip_source", restorable=dict(draft=draft, row=draft))
        web = dict(search_count=1, reading=reading, findings_ja="店名の読み。", citations=[dict(url="https://example.org")])
        reviewed = dict(rows=[skipped], repeated_search_evidence=[
            dict(reading=reading, web=web, occurrences=[[1, 2, 5]])])
        sources = dict(rows=[dict(number=1, text=text, status="ready_for_reading",
                                  units=[[0, 2, "山田"], [2, 5, surface]])])
        proposal = dict(status="proposed", surface=surface, reading=reading,
                        answer=dict(lemma=surface, reading=reading, pos="proper", reason="店名"),
                        sudachi_pos=["名詞", "固有名詞", "一般", "*", "*", "*"],
                        evidence=[dict(number=1, span=[2, 5])])
        candidates = dict(voting="document", candidates={"1": proposal})
        with TemporaryDirectory() as temp, patch("yomi_api_cache.urlopen", side_effect=AssertionError):
            bundle = Path(temp) / "pages"
            build(reviewed, drafts, sources, [dict(number=1, sentences=[1])], bundle,
                  dictionary_candidates=candidates)
            doc = json.loads((bundle / "documents/1.json").read_bytes())
            saved = doc["sentences"][0]["restorable"]
            self.assertEqual(saved["known_names"][0]["span"], [0, 2])
            self.assertEqual(saved["search_evidence"][0]["note_ja"], web["findings_ja"])
            candidate, = saved["dictionary"]
            approval = dict(op="approve_bulk", doc=1)
            issue = dict(format="ja-yomi-review-issue-v1", submission=str(uuid4()),
                         revisions={"1": doc["revision"]}, operations=[approval],
                         dictionary_review=dict(disabled=[], enabled={}, support={}))
            state = {}
            _, untouched = apply(bundle, issue, {}, state)
            self.assertEqual(untouched[1]["sentences"][0]["status"], "skip_source")
            self.assertEqual(state["submissions"][issue["submission"]]["dictionary_entries"], [])
            self.assertNotIn("dictionary_vote_history", state)
            key = json.dumps([surface, reading], ensure_ascii=False, separators=(",", ":"))
            issue["dictionary_review"]["enabled"][key] = candidate["decision"]["proposal"]
            with self.assertRaisesRegex(ValueError, "absent from the submitted documents"):
                apply(bundle, issue, {}, {})
            issue["operations"].insert(0, dict(op="unskip", doc=1, sentence=1))
            state = {}
            entry = dict(surface=surface, reading=reading)
            with patch("apply_yomi_review_issue.registration_rows", return_value=[entry]):
                _, updated = apply(bundle, issue, {}, state, defer_dictionary=True)
        restored, = updated[1]["sentences"]
        self.assertEqual(restored["status"], "draft")
        self.assertEqual(restored["known_names"], saved["known_names"])
        self.assertEqual(restored["search_evidence"], saved["search_evidence"])
        self.assertEqual(state["submissions"][issue["submission"]]["dictionary_entries"], [entry])
        self.assertEqual(restored["dictionary"][0]["pending_registration"], issue["submission"])

    def test_skipped_tentative_boundaries_receive_ruby_and_restore_as_pending(self):
        text = "国共にある。"
        prepared = prepare_annotation(text, sudachi_b(reviewed=True))
        tentative = [(0, 1, "国"), (1, 2, "共"), (2, 3, "に"), (3, 5, "ある"), (5, 6, "。")]
        screening = dict(rows=[dict(number=1, text=text, api_view=boundary_view(prepared)[0],
                                     answer=dict(grammar="OK", boundary="REVIEW: 国 共"))])
        repair = dict(number=1, text=text, status="review", reason="segmentation_loop",
                      units=prepared["units"], initial_units=tentative, rounds=[dict(target=dict(spans=[[0, 2]]))])
        intake = dict(rows=[dict(number=1, text=text, skip=False)])
        tokenizer = annotation_dictionary().create()
        result, = prepare_rows(screening, dict(rows=[repair]), intake, tokenizer)
        self.assertEqual(result["status"], "boundary_review")
        draft, = prepare_rows(screening, dict(rows=[repair]), intake, tokenizer,
                              retain_source_skips=True, read_tentative=True)
        self.assertEqual(draft["status"], "draft")
        targets = [unit for unit in draft["units"] if "number" in unit]
        for unit, raw in zip(targets, ("コク?", "キョウ"), strict=True):
            attach_reading(unit, raw)
        project_drafts([draft])
        note = "「国共」は「国境」の誤変換と判定。"
        rows = [dict(number=1, text=text, status="skip_source", reason=dict(reason=note),
                     restorable=dict(draft=draft, row=draft))]
        source = dict(rows=[dict(number=1, text=text, status="ready_for_reading")])
        with TemporaryDirectory() as temporary:
            bundle = Path(temporary) / "pages"
            build(dict(rows=rows), dict(rows=[]), source, [dict(number=1, sentences=[1])], bundle)
            doc = json.loads((bundle / "documents/1.json").read_bytes())
            self.assertEqual(doc["sentences"][0]["source_skip_note"], note)
            issue = dict(format="ja-yomi-review-issue-v1", submission=str(uuid4()),
                         revisions={"1": doc["revision"]}, operations=[dict(op="unskip", doc=1, sentence=1)])
            with patch("yomi_api_cache.urlopen", side_effect=AssertionError("unexpected API request")):
                _, updated = apply(bundle, issue, {}, {})
        restored, = updated[1]["sentences"]
        self.assertEqual((restored["status"], restored["text"]), ("boundary_review", text))
        self.assertEqual(restored["tentative_boundary"]["spans"], [[0, 2]])
        self.assertEqual([(u["surface"], u["reading"], u["review"]) for u in restored["units"][:2]],
                         [("国", "コク", ["uncertain_reading"]), ("共", "キョウ", [])])
        self.assertTrue(all(u["ruby"] for u in restored["units"][:2]))

    def test_public_bundle_and_issue_importer_keep_only_opaque_markers(self):
        rows = [
            dict(number=1, status="skip_alphabet", text="公開する原文。"),
            dict(number=2, status="excluded"),
            dict(number=3, status="excluded"),
            dict(number=4, status="privacy_review"),
        ]
        evidence = dict(rows=rows)
        sources = dict(rows=[dict(number=1, status="ready_for_reading", text=rows[0]["text"]),
                             dict(number=2, text="非公開の確認用文字列")])
        numbering = [dict(number=1, sentences=[1, 2]), dict(number=2, sentences=[3]),
                     dict(number=3, sentences=[4])]
        with TemporaryDirectory() as temporary:
            output = Path(temporary) / "pages"
            self.assertEqual(build(evidence, evidence, sources, numbering, output),
                             dict(documents=2, sentences=1))
            load = lambda file: json.loads((output / file).read_bytes())
            doc = load("documents/1.json")
            hidden = load("documents/2.json")
            self.assertEqual(doc["sentences"], [rows[0], dict(number=2, status="excluded", pre_screened=True)])
            self.assertEqual(hidden["state"], "excluded")
            self.assertEqual(hidden["sentences"], [])
            self.assertTrue(hidden["pre_screened"])
            self.assertTrue(load("index.json")["documents"][1]["pre_screened"])
            self.assertFalse((output / "documents/3.json").exists())
            self.assertNotIn("非公開の確認用文字列", str(doc))

            def issue(doc_number, revision, **op):
                return dict(format="ja-yomi-review-issue-v1", submission=str(uuid4()),
                            revisions={str(doc_number): revision}, operations=[dict(doc=doc_number, **op)])

            with self.assertRaisesRegex(ValueError, "cannot be edited"):
                apply(output, issue(2, hidden["revision"], op="unskip"), {}, {})
            with self.assertRaisesRegex(ValueError, "does not belong"):
                apply(output, issue(1, doc["revision"], op="unskip", sentence=2), {}, {})
            index, changed = apply(output, issue(1, doc["revision"], op="exclude", sentence=1), {}, {})
            self.assertEqual(changed[1]["state"], "excluded")
            self.assertEqual(changed[1]["sentences"], [])
            self.assertNotIn("pre_screened", changed[1])
            self.assertEqual(index["documents"][0]["count"], 0)


if __name__ == "__main__":
    unittest.main()
