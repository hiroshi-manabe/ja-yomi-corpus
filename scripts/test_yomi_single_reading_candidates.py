import unittest

from sudachipy import SplitMode

from bccwj_ruby import katakana
from yomi_lexicon import annotation_dictionary
from yomi_single_reading_candidates import component, component_candidates, merged_readings, shortcut_exclusion


class SingleReadingCandidateTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dictionary = annotation_dictionary()
        cls.tokenizer = cls.dictionary.create()

    def lookup(self, surface):
        return [(m.part_of_speech()[:2], m.part_of_speech()[5], katakana(m.reading_form()))
                for m in self.dictionary.lookup(surface)]

    def readings(self, surface):
        return merged_readings(self.lookup, tuple(map(component, self.tokenizer.tokenize(surface, SplitMode.B))))

    def test_inflection_can_have_multiple_compatible_stems(self):
        self.assertEqual(self.readings("勝って"), {"カッテ", "マサッテ"})

    def test_draw_verb_has_both_dictionary_variants(self):
        self.assertEqual(self.readings("描く"), {"エガク", "カク"})
        self.assertEqual(self.readings("描いて"), {"エガイテ", "カイテ"})

    def test_noun_reading_does_not_bleed_into_a_verb_merge(self):
        self.assertEqual(self.readings("変えました"), {"カエマシタ"})

    def test_a_kanji_token_without_reading_evidence_stays_unresolved(self):
        part = ("未知", ("名詞", "普通名詞"), "*", "")
        self.assertFalse(component_candidates(lambda _: (), part))

    def test_shortcut_excludes_digit_by_digit_kanji_sequences(self):
        for surface in ("一二三八", "二〇二四年", "二○二四", "二◯二四", "七五三", "加藤一二三", "一二◯"):
            with self.subTest(surface=surface):
                self.assertEqual(shortcut_exclusion(surface), "kanji_digit_sequence")

    def test_shortcut_does_not_exclude_unit_bearing_numbers_as_digit_sequences(self):
        for surface in ("二千二十四", "十二三", "二十", "一人", "〇点", "山々", "持ち上げ", "メーカー"):
            with self.subTest(surface=surface):
                self.assertIsNone(shortcut_exclusion(surface))

    def test_shortcut_excludes_other_writing_systems_and_symbols(self):
        for surface in ("14日", "１人", "i", "α線", "関ジャニ∞", "〆切"):
            with self.subTest(surface=surface):
                self.assertEqual(shortcut_exclusion(surface), "non_kanji_or_kana")
