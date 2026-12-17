import unittest

from sudachipy import SplitMode

from yomi_lexicon import annotation_dictionary


class NumeralVariantTest(unittest.TestCase):
    def test_voiced_sen_is_available_without_changing_default(self):
        dictionary = annotation_dictionary()
        readings = {m.reading_form() for m in dictionary.lookup("千")
                    if m.part_of_speech()[:2] == ("名詞", "数詞")}
        self.assertTrue({"セン", "ゼン"} <= readings)
        tokenizer = dictionary.create(SplitMode.B)
        for text in ("千", "千人", "千円"):
            self.assertEqual(tokenizer.tokenize(text)[0].reading_form(), "セン")
