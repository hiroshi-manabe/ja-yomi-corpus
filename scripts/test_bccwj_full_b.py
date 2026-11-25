from collections import Counter
import unittest

from bccwj_boundary_review import align_readings, apply_mayor_title, apply_office_titles, restore_dictionary_b
from bccwj_full_b import numeric_readings
from yomi_segmentation import sudachi_b, sudachi_b_lexicon


def source(a, b, kana):
    return {"span": [a, b], "source": [["", "", kana]]}


class ReviewedTitleTest(unittest.TestCase):
    def test_mayor_title_keeps_source_kana_and_splits_city_prefix(self):
        records = [{"span": [0, 3], "reading": "ヤスギシ", "source_spans": [0]},
                   {"span": [3, 4], "reading": "チョウ", "source_spans": [1]}]
        original = dict(text="安来市長", b_units=[[0, 3, "安来市"], [3, 4, "長"]],
                        active_readings=records, readings=records)
        reviewed = apply_mayor_title(original, 2, "安来", "ヤスギ")
        self.assertEqual(reviewed["b_units"], [[0, 2, "安来"], [2, 4, "市長"]])
        self.assertEqual(reviewed["readings"], records)
        self.assertEqual([r["reading"] for r in reviewed["active_readings"]], ["ヤスギ", "シ", "チョウ"])
        self.assertEqual([r["source_spans"] for r in reviewed["active_readings"]], [[0], [0], [1]])
        self.assertEqual(original["b_units"], [[0, 3, "安来市"], [3, 4, "長"]])
        with self.assertRaisesRegex(ValueError, "reading changed"):
            apply_mayor_title(original, 2, "安来", "アンライ")

    def test_mayor_title_join_keeps_both_ruby_candidates(self):
        readings = [{"span": [0, 1], "reading": "シ"}, {"span": [1, 2], "reading": "チョウ"}]
        original = dict(text="市長", b_units=[[0, 1, "市"], [1, 2, "長"]], active_readings=readings)
        reviewed = apply_mayor_title(original, 0, "", "")
        self.assertEqual(reviewed["b_units"], [[0, 2, "市長"]])
        self.assertEqual(reviewed["active_readings"], readings)

    def test_office_title_joins_preserve_separate_readings_and_other_titles(self):
        readings = [{"span": [0, 3], "reading": "ジムキョク"}, {"span": [3, 4], "reading": "チョウ"}]
        original = dict(text="事務局長と部長、文教部長官",
                        b_units=[[0, 3, "事務局"], [3, 4, "長"], [4, 5, "と"], [5, 6, "部"], [6, 7, "長"],
                                 [7, 8, "、"], [8, 11, "文教部"], [11, 13, "長官"]],
                        active_readings=readings, readings=readings, boundary_review=[{"reason": "previous_review"}])
        revised = apply_office_titles(original, ((0, "事務局"), (5, "部")))
        self.assertEqual([u[2] for u in revised["b_units"]], ["事務局長", "と", "部長", "、", "文教部", "長官"])
        self.assertEqual(revised["active_readings"], readings)
        self.assertEqual(revised["readings"], readings)
        self.assertEqual(revised["boundary_review"][0]["reason"], "previous_review")
        self.assertEqual([r["span"] for r in revised["boundary_review"][1:]], [[0, 4], [5, 7]])
        self.assertEqual(original["b_units"][0], [0, 3, "事務局"])
        with self.assertRaisesRegex(ValueError, "boundaries or surface changed"):
            apply_office_titles(original, ((8, "文教部"),))

    def test_b_review_distinguishes_titles_compounds_and_numeric_exceptions(self):
        text = "事務局長と業者、販売業者に１４日"
        forms = ("事務局長", "と", "業", "者", "、", "販売業", "者", "に", "１４日")
        units = []
        start = 0
        for form in forms:
            units.append([start, start + len(form), form])
            start += len(form)
        readings = [{"span": [5, 6], "reading": "ギョウ"}, {"span": [6, 7], "reading": "シャ"}]
        record = dict(text=text, b_units=units, active_readings=readings,
                      numeric_unit_merges=[{"span": [13, 16]}])
        counts = Counter()
        revised = restore_dictionary_b(record, sudachi_b(), sudachi_b_lexicon(), counts)
        self.assertEqual([u[2] for u in revised["b_units"]],
                         ["事務局", "長", "と", "業者", "、", "販売業", "者", "に", "１４日"])
        self.assertEqual(revised["active_readings"], readings)
        self.assertEqual(counts["restored_regions"], 1)
        self.assertEqual(counts["gyosha_joins"], 1)

    def test_opaque_reading_keeps_original_evidence_and_flags_each_part(self):
        reading = {"span": [0, 2], "reading": "ショウガク", "source_spans": [0]}
        record = dict(text="小○", active_readings=[reading])
        counts = Counter()
        aligned, original = align_readings(record, [(0, 1, "小"), (1, 2, "○")],
                                          {(0, 1): "ショウ", (1, 2): "マル"}, counts)
        self.assertEqual(original, [reading])
        self.assertEqual([r["span"] for r in aligned], [[0, 1], [1, 2]])
        self.assertTrue(all(r["review"] and r["reading"] is None for r in aligned))
        self.assertEqual(counts["kana_splits_for_review"], 1)


class NumericReadingTest(unittest.TestCase):
    def test_whole_span_uses_source_and_preserves_width(self):
        result, = numeric_readings("１４日", [source(0, 2, "ジュウ"), source(2, 3, "ヨッカ")])
        self.assertEqual(result["span"], [0, 3])
        self.assertEqual(result["reading"], "ジュウヨッカ")
        self.assertEqual(result["source_spans"], [0, 1])

    def test_keeps_source_variant_and_flags_ambiguous_edge(self):
        day, = numeric_readings("１日と1つ", [source(0, 2, "ツイタチ"),
                                                  source(2, 5, "トヒトツ")])
        self.assertEqual(day["reading"], "ツイタチ")


    def test_no_guess_for_a_different_reading_or_ordinary_counter(self):
        result, = numeric_readings("20日と1本と114日", [source(0, 3, "ニジュウニチ")])
        self.assertEqual(result["source_kana"], "ニジュウニチ")
        self.assertEqual(result["review"], "source_kana_outside_inventory")
        self.assertIsNone(result["reading"])

    def test_calendar_override_and_duration_source_split(self):
        day, = numeric_readings("２４日", [source(0, 2, "ニジュウヨン"), source(2, 3, "ニチ")])
        self.assertEqual(day["reading"], "ニジュウヨッカ")
        self.assertTrue(day["policy_override"])
        day, = numeric_readings("３日間", [source(0, 1, "ミッ"), {"span": [1, 3], "source": [["日間", "日間", "カカン"]]}])
        self.assertEqual(day["reading"], "ミッカ")
        self.assertEqual(day["suffix_after_source_split"], {"span": [2, 3], "reading": "カン"})

    def test_context_prevents_false_numeric_joins(self):
        self.assertEqual(numeric_readings("２０日経", [
            source(0, 2, "ニジュウ"), source(2, 4, "ニッケイ"),
        ]), [])
        self.assertEqual(numeric_readings("１．５日", [source(2, 3, "ゴ"), source(3, 4, "ニチ")]), [])
        self.assertEqual(numeric_readings("第３日", [source(1, 2, "ミッ"), source(2, 3, "カ")]), [])
        self.assertEqual(numeric_readings("１人暮らし", [source(0, 5, "ヒトリグラシ")]), [])

    def test_final_numeral_in_day_list_or_range_stays_separate(self):
        for text, a, kana in (("５、６日", 2, "ロク"), ("2〜3日", 2, "ミッ"),
                             ("23 ～ 24日", 5, "ニジュウヨン")):
            with self.subTest(text=text):
                self.assertEqual(numeric_readings(text, [
                    source(a, len(text)-1, kana), source(len(text)-1, len(text), "ニチ"),
                ]), [])

    def test_active_reading_split_and_opaque_reading_stay_inside_units(self):
        from bccwj_full_b import bounded_readings

        units = [[0, 2, "一人"], [2, 5, "暮らし"]]
        original = [source(0, 5, "ヒトリグラシ")]
        pending = bounded_readings(units, original, [], [], [])
        self.assertEqual([r["span"] for r in pending], [[0, 2], [2, 5]])
        self.assertTrue(all(r["review"] and r["reading"] is None for r in pending))
        split = [{"source_span": 0, "parts": [
            {"span": [0, 2], "reading": "ヒトリ"}, {"span": [2, 5], "reading": "グラシ"},
        ]}]
        result = bounded_readings(units, original, split, [], [])
        self.assertEqual([r["reading"] for r in result], ["ヒトリ", "グラシ"])

    def test_lexical_exception_merges_units_but_range_does_not(self):
        from bccwj_full_b import merge_numeric_units

        for text, units, readings, expected in (
            ("１４日", [[0, 2, "１４"], [2, 3, "日"]], [source(0, 2, "ジュウヨン"), source(2, 3, "ニチ")],
             [[0, 3, "１４日"]]),
            ("１つ", [[0, 1, "１"], [1, 2, "つ"]], [source(0, 1, "ヒト"), source(1, 2, "ツ")],
             [[0, 2, "１つ"]]),
            ("５、６日", [[0, 1, "５"], [1, 2, "、"], [2, 3, "６"], [3, 4, "日"]],
             [source(2, 3, "ロク"), source(3, 4, "ニチ")],
             [[0, 1, "５"], [1, 2, "、"], [2, 3, "６"], [3, 4, "日"]]),
        ):
            with self.subTest(text=text):
                merged, changes = merge_numeric_units(text, units, numeric_readings(text, readings, units))
                self.assertEqual(merged, expected)
                self.assertEqual(bool(changes), units != expected)

    def test_kanji_numeral_runs_preserve_lexical_exceptions(self):
        from bccwj_full_b import unannotated_numerals, suppress_numerals

        def row(a, b, kana):
            columns = [""] * 26
            columns[2:4] = [str(10*a), str(10*b)]
            columns[25] = kana
            return columns

        text = "二〇一〇年、七五三、加藤一二三、十三。"
        ranges = unannotated_numerals(text, [row(6, 9, "シチゴサン"), row(12, 15, "ヒフミ")], 0)
        self.assertEqual([text[a:b] for a,b in ranges], ["二〇一〇", "十三"])
        [number, suffix] = suppress_numerals([
            {"span": [0, 5], "reading": "ニセンジュウネン", "review": False, "source_spans": [0]},
        ], ranges)
        self.assertEqual(number["status"], "intentionally_unannotated_numeral")
        self.assertEqual(suffix["span"], [4, 5])
        self.assertTrue(suffix["review"])

    def test_cleanup_groups_faces_and_keeps_parenthesized_prose(self):
        from bccwj_manual_cleanup import faces

        text = "ヽ（＾ｏ＾）丿（￣人￣＊）（大手メーカー）（コーホート）（ＮＴＴ出版）"
        self.assertEqual([text[a:b] for a,b in faces(text)], ["ヽ（＾ｏ＾）丿", "（￣人￣＊）"])
