"""Keep deterministic numeric postprocessing in sync with the Pages comparison."""
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from sudachipy import SplitMode

from apply_yomi_review_issue import registered_merge_refresh
from build_yomi_pages import (add_range_readings, build, clear_numeric_boundary_changes, local_reading_row, prepared_readings,
                             refresh_comparison_baseline, refresh_reading_requirements, refresh_ruby_alignments)
from yomi_boundary_memory import remembered_layouts
from yomi_reading_pilot import sudachi_baseline_metadata
from yomi_repeated_expressions import groups, prune_groups
from yomi_test_fixtures import fixed_sudachi_dictionary, prepare_fixed_annotation


class NumericBaselineTests(unittest.TestCase):
    def setUp(self):
        self.tokenizer = fixed_sudachi_dictionary().create(SplitMode.B)

    def baseline(self, text):
        prepared = prepare_fixed_annotation(text)
        tokens = self.tokenizer.tokenize(text)
        prepared["sudachi_meta"] = sudachi_baseline_metadata(text, tokens, self.tokenizer)
        return prepared

    def test_reviewed_digit_ruby_stays_on_the_selected_occurrence(self):
        kana = "ゼロゼロナイン"
        reviewed = dict(surface="０0９", reading=kana, target=True, ruby=[], review=["no_alignment"],
                        choices=[dict(reading=kana, ruby=[]), dict(reading=None, ruby=[])])
        plain = dict(surface="０0９", reading=None, target=False, ruby=[], review=[], choices=[])
        doc = dict(number=1, sentences=[dict(text="０0９", units=[reviewed]), dict(text="０0９", units=[plain])])
        self.assertEqual(refresh_ruby_alignments([doc]), {1})
        self.assertFalse(refresh_ruby_alignments([doc]))
        self.assertFalse(refresh_reading_requirements(doc))
        self.assertEqual(reviewed["ruby"], [[0, 3, kana]])
        self.assertEqual(reviewed["choices"], [dict(reading=kana, ruby=reviewed["ruby"]), dict(reading=None, ruby=[])])
        self.assertEqual((plain["target"], plain["reading"], plain["ruby"], plain["choices"]), (False, None, [], []))
        add_range_readings(doc, "X０0９", lambda _: ("エックス",))
        self.assertEqual(set(doc["split_readings"]), {"X", "X０", "X０0", "X０0９"})

    def test_digit_readings_do_not_create_linked_groups_or_learned_splits(self):
        name, digits, kana = "サイボーグ", "009", "ゼロゼロナイン"
        split = [(name, name), (digits, kana)]
        self.assertFalse(remembered_layouts({"1": dict(before=[(name + digits, name + kana)], after=split)}))
        units = [dict(surface=name, start=0, end=len(name), target=False, reading=name),
                 dict(surface=digits, start=len(name), end=len(name + digits), target=False, reading=None)]
        doc = dict(sentences=[dict(number=n, status="draft", text=name + digits, units=units) for n in (1, 2)])
        self.assertFalse(groups(doc, [digits]))
        full, = groups(doc, [name + digits])
        self.assertEqual(full["surface"], name + digits)
        doc["repeated_expressions"] = [dict(surface=digits, occurrences=[
            [n, len(name), len(name + digits)] for n in (1, 2)])]
        prune_groups(doc)
        self.assertNotIn("repeated_expressions", doc)

    def test_fresh_build_compares_final_numeric_layout(self):
        text = "49号線"
        prepared = self.baseline(text)
        row, spans = local_reading_row(text, prepared, prepared_readings(prepared))
        self.assertEqual(spans, [(2, 4)])
        row.update(status="draft", number=1)
        receipt = {k: prepared[k] for k in ("units", "sudachi_b", "sudachi_meta")}
        source = dict(rows=[dict(text=text, number=1, status="ready_for_reading")])
        draft = dict(rows=[dict(number=1, text=text, units=[], sudachi_baseline=receipt)])
        with TemporaryDirectory() as tmp:
            out = Path(tmp) / "pages"
            build(dict(rows=[row]), draft, source, [dict(number=1, sentences=[1])], out)
            line, = json.loads((out / "documents/1.json").read_bytes())["sentences"]
        self.assertEqual([(u["surface"], u["reading"]) for u in line["units"]],
                         [("49", None), ("号", "ゴウ"), ("線", "セン")])
        self.assertTrue(all("Boundary correction" not in u["changes"] for u in line["units"]))

    def test_match_requires_both_halves_with_local_reading(self):
        for text, expected, wrong in (("3分間", "プン", "フン"), ("5分間", "フン", "プン")):
            with self.subTest(text):
                baseline = self.baseline(text)
                readings = prepared_readings(baseline)
                units = [dict(start=1, end=2, reading=wrong, changes=["Boundary correction"]),
                         dict(start=2, end=3, reading="カン", changes=["Boundary correction"])]
                original = deepcopy(units)
                self.assertEqual(clear_numeric_boundary_changes(text, units, baseline, readings), 0)
                self.assertEqual(units, original)
                units[0]["reading"] = expected
                self.assertEqual(clear_numeric_boundary_changes(text, units[:1], baseline, readings), 0)
                self.assertEqual(clear_numeric_boundary_changes(text, units, baseline, readings, [(2, 3)]), 0)
                self.assertEqual(clear_numeric_boundary_changes(text, units, baseline, readings), 2)

    def test_lexical_join_and_unrelated_span(self):
        text = "十分だ"
        prepared = dict(units=[(0, 1, "十"), (1, 2, "分"), (2, 3, "だ")])
        units = [dict(start=0, end=2, reading="ジュウブン", changes=["Boundary correction"]),
                 dict(start=2, end=3, reading="ダ", changes=["Boundary correction"])]
        readings = {(0, 1): "ジュウ", (1, 2): "ブン"}
        self.assertEqual(clear_numeric_boundary_changes(text, units, prepared, readings), 1)
        self.assertEqual([u["changes"] for u in units], [[], ["Boundary correction"]])

    def test_native_counts_match_arabic_defaults_and_dates_match_after_join(self):
        for word, kana in (("六つ", "ムッツ"), ("八つ", "ヤッツ")):
            baseline = self.baseline(word)
            self.assertEqual(prepared_readings(baseline)[0, 2], kana)
        baseline = dict(units=[(0, 2, "二十"), (2, 3, "四"), (3, 4, "日")])
        units = [dict(start=0, end=4, reading="ニジュウヨッカ", changes=["Boundary correction"])]
        readings = {(0, 2): "ニジュウ", (2, 3): "ヨッ", (3, 4): "カ"}
        self.assertEqual(clear_numeric_boundary_changes("二十四日", units, baseline, readings), 1)

    def test_registered_duration_cannot_undo_the_numeric_split(self):
        dictionary, token = Mock(), Mock()
        dictionary.create.return_value.tokenize.return_value = [token]
        token.begin.return_value, token.end.return_value = 0, 2
        token.dictionary_id.return_value = 1
        token.surface.return_value, token.reading_form.return_value = "一日", "イチニチ"
        refresh = registered_merge_refresh(dictionary, {("一日", "イチニチ")})
        units = [dict(start=i, end=i+1, surface=s, reading=k, review=[], target=True)
                 for i, (s, k) in enumerate([("一", "イチ"), ("日", "ニチ")])]
        doc = dict(state="bulk", sentences=[dict(status="draft", text="一日", units=units)])
        with patch("apply_yomi_review_issue.prepare_annotation", return_value=dict(units=[(0, 2, "一日")])):
            self.assertEqual(refresh(doc), 0)

    @patch("yomi_segmentation.approved_boundary_joins", return_value=())
    @patch("yomi_boundary_joins.dictionary_join_index", return_value={})
    def test_refresh_only_removes_boundary_flags_on_waiting_rows(self, *_):
        units = [dict(start=0, end=1, reading="ナン", changes=["Boundary correction", "Reading review"]),
                 dict(start=1, end=2, reading="カイ", review=["uncertain"], changes=["Boundary correction"])]
        row = dict(text="何回", status="draft", units=units)
        doc = dict(state="bulk", sentences=[row, dict(text="何回", status="skip_source", restorable=deepcopy(row))])
        original = deepcopy(doc)

        def refresh(item):
            return refresh_comparison_baseline(item, self.tokenizer, lambda _: ())

        self.assertEqual(refresh(dict(doc, state="completed")), 0)
        self.assertEqual(refresh(dict(doc, skipped=True)), 0)
        self.assertEqual(doc, original)
        self.assertEqual(refresh(doc), 4)
        self.assertEqual(refresh(doc), 0)
        self.assertEqual(units[0]["changes"], ["Reading review"])
        self.assertEqual(units[1]["review"], ["uncertain"])
        self.assertEqual(doc["sentences"][1]["restorable"]["units"], units)
