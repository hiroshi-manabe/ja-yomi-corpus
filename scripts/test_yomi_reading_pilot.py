import unittest

from yomi_reading_pilot import attach_reading, reading_view
from yomi_segmentation import prepare_annotation, sudachi_b


class ReadingPilotTest(unittest.TestCase):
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

    def test_native_count_spelling_variants_use_the_expected_reading_path(self):
        prepared = prepare_annotation("３ツとよっつ。", sudachi_b(reviewed=True))
        view, units = reading_view(prepared, prepared["units"])
        self.assertIn("[1:３ツ]", view)
        self.assertEqual(next(unit for unit in units if unit["surface"] == "よっつ")["reading"], "ヨッツ")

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
