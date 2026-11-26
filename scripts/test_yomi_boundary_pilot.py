import unittest

from yomi_boundary_pilot import boundary_view, checked_spans
from yomi_segmentation import prepare_annotation, sudachi_b


class BoundaryPilotTest(unittest.TestCase):
    def test_kaomoji_is_masked_and_a_neighboring_quote_keeps_its_offsets(self):
        text = "昨日は三日月(>_<)。"
        prepared = prepare_annotation(text, sudachi_b(reviewed=True))
        view, tokens = boundary_view(prepared)
        self.assertEqual(view, "昨日 は 三 日 月 《顔文字1》 。")
        self.assertEqual(prepared["kaomoji_spans"], [(6, 11)])
        self.assertEqual(checked_spans(["三 日 月", "月 《顔文字1》"], tokens),
                         [{"quote": "三 日 月", "span": [3, 6]},
                          {"quote": "月 《顔文字1》", "span": None}])

    def test_repeated_and_changed_quotes_stay_unresolved(self):
        tokens = [(0, 1, "あ", False), (1, 2, "あ", False)]
        self.assertEqual(checked_spans("OK", tokens), [])
        self.assertEqual(checked_spans(["あ", "ああ"], tokens),
                         [{"quote": "あ", "span": None}, {"quote": "ああ", "span": None}])
