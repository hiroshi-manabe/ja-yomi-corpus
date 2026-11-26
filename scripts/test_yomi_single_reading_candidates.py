import unittest

from sudachipy import SplitMode

from bccwj_ruby import katakana
from yomi_lexicon import annotation_dictionary
from yomi_single_reading_candidates import component, component_candidates, merged_readings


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

    def test_draw_verb_adds_missing_dictionary_variant(self):
        self.assertEqual(self.readings("描く"), {"エガク", "カク"})
        self.assertEqual(self.readings("描いて"), {"エガイテ", "カイテ"})

    def test_noun_reading_does_not_bleed_into_a_verb_merge(self):
        self.assertEqual(self.readings("変えました"), {"カエマシタ"})

    def test_a_kanji_token_without_reading_evidence_stays_unresolved(self):
        part = ("未知", ("名詞", "普通名詞"), "*", "", "未知")
        self.assertFalse(component_candidates(lambda _: (), part))
