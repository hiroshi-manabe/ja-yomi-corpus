import unittest
from unittest.mock import patch

from sudachipy import SplitMode

from yomi_lexicon import annotation_dictionary
from yomi_reading_pilot import assign_isolated, attach_reading, prepared_alphabet_readings, reading_view, sudachi_baseline_metadata, tentative_boundary
from yomi_segmentation import prepare_annotation, sudachi_b


class ReadingPilotTest(unittest.TestCase):
    def test_tentative_boundary_uses_the_last_valid_units_or_the_baseline_after_a_loop(self):
        text = "盛りだくさん"
        initial = [(0, 2, "盛り"), (2, 6, "だくさん")]
        only = [(0, 6, text)]
        repair = dict(initial_units=initial, units=only, rounds=[
            dict(target=dict(spans=[[0, 6]])), dict(target=dict(spans=[[2, 6]]))])
        self.assertEqual(tentative_boundary(text, repair, None), dict(units=only, spans=[[2, 6]]))
        loop = dict(repair, reason="segmentation_loop")
        self.assertEqual(tentative_boundary(text, loop, None), dict(units=initial, spans=[[0, 6]]))

    def test_reading_defaults_preserve_dictionary_provenance_and_compounds(self):
        dictionary = annotation_dictionary()
        tokenizer = dictionary.create()
        text = "私には、日本の日本銀行が見えます。"
        tokens = tokenizer.tokenize(text, SplitMode.B)
        meta = sudachi_baseline_metadata(text, tokens, tokenizer)
        self.assertEqual([(m["reading"], m.get("prepared_reading"), m["user_dictionary"])
                          for token, m in zip(tokens, meta) if token.surface() in {"私", "日本"}],
                         [("ワタクシ", "ワタシ", False), ("ニッポン", "ニホン", False), ("ニッポン", None, False)])
        text = "そう言う。"
        tokens = tokenizer.tokenize(text, SplitMode.B)
        meta = sudachi_baseline_metadata(text, tokens, tokenizer)
        self.assertEqual(meta[1], dict(reading="ユウ", prepared_reading="イウ", user_dictionary=False))
        for surface, readings in (("私", {"ワタシ", "ワタクシ", "アタシ"}), ("日本", {"ニホン", "ニッポン"}),
                                  ("言う", {"イウ", "ユウ"})):
            entries = dictionary.lookup(surface)
            self.assertTrue(all(entry.dictionary_id() == 0 for entry in entries))
            self.assertLessEqual(readings, {entry.reading_form() for entry in entries})

    @patch("yomi_reading_pilot.assign_batch")
    def test_invalid_reading_batches_keep_valid_sentences(self, assign_batch):
        rows = [dict(number=i, units=[dict(number="1", surface="漢字", reading=None)]) for i in (1, 2, 3)]

        def respond(batch, _):
            numbers = [str(row["number"]) for row in batch]
            if "2" in numbers:
                raise ValueError("Incomplete readings")
            for row in batch:
                attach_reading(row["units"][0], "カンジ")
            return dict(numbers=numbers, cached=False)

        assign_batch.side_effect = respond
        calls = assign_isolated(rows, None)
        self.assertEqual([row["units"][0]["reading"] for row in rows], ["カンジ", None, "カンジ"])
        self.assertEqual(rows[1]["units"][0]["review"], ["no_candidate"])
        self.assertIn(dict(numbers=["2"], format_error=True), calls)

    def test_registered_digit_letter_word_survives_numeric_postprocessing(self):
        tokenize = sudachi_b(reviewed=True)
        for text, surfaces in (
            ("3Dプリンター", ["3D", "プリンター"]),
            ("３Ｄ映像", ["３Ｄ", "映像"]),
            ("13D", ["13", "D"]),
            ("10kg", ["10", "kg"]),
        ):
            with self.subTest(text=text):
                prepared = prepare_annotation(text, tokenize)
                self.assertEqual([surface for _, _, surface in prepared["units"]], surfaces)
                _, units = reading_view(prepared, prepared["units"])
                self.assertEqual("number" in units[0], text.startswith(("3D", "３Ｄ")))

    def test_hyphenated_designations_use_source_exact_units_and_reading_defaults(self):
        for text, expected in (
            ("Ｅ－３。", [("Ｅ", "イー"), ("－", None), ("３", None)]),
            ("M-1グランプリ。", [("M-1", "エムワン"), ("グランプリ", None)]),
            ("M-1の部品。", [("M", "エム"), ("-", None), ("1", None), ("の", None), ("部品", None)]),
            ("7-Eleven。", [("7-Eleven", "セブンイレブン")]),
            ("Wi‑Fi。", [("Wi‑Fi", "ワイファイ")]),
        ):
            with self.subTest(text=text):
                prepared = prepare_annotation(text, sudachi_b(reviewed=True))
                _, units = reading_view(prepared, prepared["units"])
                self.assertEqual([(u["surface"], u.get("prepared_reading")) for u in units[:-1]], expected)
                self.assertTrue(all("number" not in u for u in units if u["surface"].isdecimal()))

    def test_native_count_spelling_variants_use_the_expected_reading_path(self):
        prepared = prepare_annotation("３ツとよっつ。", sudachi_b(reviewed=True))
        view, units = reading_view(prepared, prepared["units"])
        self.assertIn("[1:３ツ]", view)
        self.assertEqual(next(unit for unit in units if unit["surface"] == "よっつ")["reading"], "ヨッツ")

    def test_common_letters_and_quantity_readings_preserve_source_units(self):
        text = "Ｍを購入し、２．５ｔの荷物を10 m運ぶ。"
        prepared = prepare_annotation(text, sudachi_b(reviewed=True))
        _, units = reading_view(prepared, prepared["units"])
        self.assertEqual("".join(unit["surface"] for unit in units), text)
        self.assertEqual({unit["surface"]: unit["prepared_reading"] for unit in units
                          if "prepared_reading" in unit},
                         {"Ｍ": "エム", "ｔ": "トン", "m": "メートル"})
        self.assertTrue(all("number" not in unit for unit in units if unit["surface"] in {"２．５", "10"}))
        unit = next(u for u in units if u["surface"] == "Ｍ")
        attach_reading(unit, None)
        self.assertEqual((unit["reading"], unit["review"]), ("エム", ["no_candidate"]))
        attach_reading(unit, "メートル")
        self.assertEqual((unit["reading"], unit["review"]), ("メートル", []))

    def test_short_symbols_keep_contextual_uses_available(self):
        text = "145NとLow-E、Ｈな話、2m+3=7と80 m/sを例示し、Hなどの文字を書く。"
        readings = prepared_alphabet_readings(text)
        self.assertEqual({(text[a:b], kana) for (a, b), kana in readings.items()},
                         {("H", "エイチ"), ("E", "イー")})

    def test_number_only_reading_targets_and_preserve_original_text(self):
        text = "Ａ子と二○二四年に会った(^^)。"
        prepared = prepare_annotation(text, sudachi_b(reviewed=True))
        view, records = reading_view(prepared, prepared["units"])
        self.assertEqual("".join(u["surface"] for u in records), text)
        self.assertNotIn("(^^)", view)
        self.assertIn("二○二四", view)
        self.assertNotIn("二○二四]", view)
        self.assertTrue(all("number" in u for u in records if "Ａ" in u["surface"]))
        self.assertEqual(next(u for u in records if u["surface"] == "(^^)")["reading"], "カオモジ")

    def test_check_katakana_and_preserve_uncertain_reading_as_a_suggestion(self):
        for surface, answer, reading, flags in (
            ("健康", "タケヤス?", "タケヤス", ["uncertain_reading"]),
            ("健康", None, None, ["no_candidate"]),
            ("健康", "けんこう", None, ["invalid_reading"]),
            ("読み", "ヨム", "ヨム", ["visible_kana_mismatch"]),
            ("四ツ谷", "ヨツヤ", "ヨツヤ", []),
        ):
            with self.subTest(surface=surface, answer=answer):
                unit = dict(surface=surface, reading=None)
                attach_reading(unit, answer)
                self.assertEqual((unit["reading"], unit["review"]), (reading, flags))
