import unittest

from build_yomi_pages import prepared_readings
from yomi_segmentation import lexical_boundaries


def units(words):
    result = []
    start = 0
    for word in words.split():
        result.append((start, start + len(word), word))
        start += len(word)
    return result


def baseline(words):
    spans = units(words)
    readings = prepared_readings({"units": spans})
    return [readings.get((a, b)) for a, b, _ in spans]


class LocalDefaultsTest(unittest.TestCase):
    def test_counter_context(self):
        self.assertEqual(baseline("一 歩"), ["イッ", "ポ"])
        self.assertEqual(baseline("一 個人"), [None, None])
        self.assertEqual(baseline("３ 本 2 本 １ 本"), [None, "ボン", None, "ホン", None, "ポン"])
        self.assertEqual(baseline("10 分 3 分 の 1"), [None, "プン", None, None, None, None])
        self.assertIsNone(baseline("3 品")[-1])
        self.assertIsNone(baseline("12 時 10 発")[-1])
        self.assertEqual(baseline("２ 万 ７１９１ 件")[1], "マン")

    def test_context(self):
        self.assertEqual(baseline("何 も")[0], "ナニ")
        self.assertIsNone(baseline("何 年")[0])
        self.assertEqual(baseline("同じ 症状 の 方 が いらっしゃる")[3], "カタ")
        self.assertEqual(baseline("北 の 方 へ")[2], "ホウ")
        self.assertEqual(baseline("制作 会社")[1], "ガイシャ")
        self.assertIsNone(baseline("各 会社")[1])
        self.assertIsNone(baseline("旅行 会社 説明 会")[1])
        self.assertEqual(baseline("施工 JavaScript ＦＯＤ"), ["セコウ", "ジャバスクリプト", "エフオーディー"])

    def test_lexical_repairs(self):
        for original, expected in [
            ("川内原 発", "川内 原発"), ("紅石 英", "紅 石英"), ("薔薇石 英", "薔薇 石英"),
            ("白 粉", "白粉"), ("上 半期", "上半期"), ("発 着", "発着"),
            ("精 一 杯", "精一杯"), ("4 回しました", "4 回 しました"),
            ("手 を 回しました", "手 を 回しました"), ("工業 界", "工業 界"),
        ]:
            with self.subTest(original=original):
                self.assertEqual(lexical_boundaries(original.replace(" ", ""), units(original)), units(expected))
        self.assertEqual(baseline("川内 原発"), ["センダイ", "ゲンパツ"])
        self.assertIsNone(baseline("川内 さん")[0])


class AlphabetReviewTest(unittest.TestCase):
    def test_dictionary_and_literal_readings(self):
        from yomi_dictionary_reading_cues import refresh_alphabet_review, ALPHABET_REVIEW
        from yomi_contextual_reading_defaults import SUDACHI_READING_CHANGE
        dictionary = {"google": ["グーグル"], "TV": ["テレビ"]}
        lookup = lambda word: dictionary.get(word, ())
        for surface, reading in [("JBA", "ジェービーエー"), ("ＪＢＡ", "ジェイビーエー"),
                                 ("abc", "エービーシー"), ("Google", "グーグル"), ("TV", "テレビ")]:
            unit = dict(surface=surface, reading=reading, target=True, changes=["Boundary correction"])
            refresh_alphabet_review(unit, lookup)
            self.assertEqual(unit["changes"], ["Boundary correction"])
        unit = dict(surface="JBA", reading="ジェービーエー", target=True,
                    changes=[SUDACHI_READING_CHANGE, "Reading review"])
        self.assertTrue(refresh_alphabet_review(unit, lookup))
        self.assertEqual(unit["changes"], ["Reading review"])
        for surface, reading in [("GANTZ", "ガンツ"), ("MERY", "メリー"), ("AKIRA", "アキラ")]:
            unit = dict(surface=surface, reading=reading, target=True, changes=["Reading review"])
            self.assertTrue(refresh_alphabet_review(unit, lookup))
            self.assertEqual(unit["changes"], ["Reading review", ALPHABET_REVIEW])
            self.assertFalse(refresh_alphabet_review(unit, lookup))
            dictionary[surface] = [reading]
            self.assertTrue(refresh_alphabet_review(unit, lookup))
            self.assertEqual(unit["changes"], ["Reading review"])

    def test_only_latin_letters(self):
        from yomi_dictionary_reading_cues import refresh_alphabet_review
        for surface, reading in [("w", None), ("A320", "エー"), ("Ｍ氏", "エムシ")]:
            unit = dict(surface=surface, reading=reading, target=True, changes=[])
            self.assertFalse(refresh_alphabet_review(unit, lambda _: ()))
