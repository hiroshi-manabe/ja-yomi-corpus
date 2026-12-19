import unittest
from unittest.mock import patch

from train_yomi_reading_classifier import fit, spans
from yomi_reading_classifier import classifier_defaults, prediction


def compare(words, word, reading):
    units = list(spans([(word,) for word in words]))
    key = units[words.index(word)][:2]
    local = {key: reading}
    return classifier_defaults("".join(words), units, local).get(key)


class ClassifierTest(unittest.TestCase):
    def test_refit_examples(self):
        self.assertEqual(compare(["多く", "の", "社員", "の", "方", "と", "お話"], "方", "ホウ"), "カタ")
        self.assertEqual(compare(["特集", "も", "行って", "います", "。"], "行って", "イッテ"), "オコナッテ")
        self.assertIsNone(compare(["遊び", "に", "行って", "います", "。"], "行って", "イッテ"))
        self.assertIsNone(compare(["その", "方", "が", "いい", "ね"], "方", "ホウ"))

    def test_no_unknown_or_third_reading_override(self):
        with patch("yomi_reading_classifier.model", return_value={"方": {"bias": 9000}}):
            for reading in (None, "ガタ", "カタ"):
                self.assertIsNone(compare(["方"], "方", reading))
            self.assertEqual(compare(["方"], "方", "ホウ"), "カタ")
            self.assertIsNone(compare(["方々"], "方々", "ホウボウ"))

    def test_abstain_with_small_margin(self):
        self.assertIsNone(prediction("良い", ["a", "b"], {"a": 2001, "b": -2}))
        self.assertEqual(prediction("良い", ["a", "b"], {"a": -2001, "b": 1}), "ヨイ")

    def test_distinct_document_support(self):
        rows = [(n, 10, ("bias", "n" + str(n)), "ホウ", "カタ") for n in (1, 2, 3)]
        self.assertEqual(fit("方", rows[:2] * 10), {})
        self.assertEqual(fit("方", rows * 2), fit("方", rows))
        self.assertEqual(set(fit("方", rows)), {"bias"})


if __name__ == "__main__":
    unittest.main()
