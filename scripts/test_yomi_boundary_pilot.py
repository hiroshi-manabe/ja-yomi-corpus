import unittest

from yomi_boundary_pilot import boundary_view, checked_spans, suppress_supported_b_splits
from yomi_segmentation import prepare_annotation, sudachi_b


class BoundaryPilotTest(unittest.TestCase):
    def test_kaomoji_is_omitted_and_a_neighboring_quote_keeps_its_offsets(self):
        text = "昨日は三日月(>_<)。"
        prepared = prepare_annotation(text, sudachi_b(reviewed=True))
        view, tokens = boundary_view(prepared)
        self.assertEqual(view, "昨日 は 三 日 月 。")
        self.assertEqual(prepared["kaomoji_spans"], [(6, 11)])
        self.assertEqual(checked_spans(["三 日 月", "月 。"], tokens),
                         [{"quote": "三 日 月", "span": [3, 6]},
                          {"quote": "月 。", "span": None}])

    def test_repeated_and_changed_quotes_stay_unresolved(self):
        tokens = [(0, 1, "あ", False), (1, 2, "あ", False)]
        self.assertEqual(checked_spans("OK", tokens), [])
        self.assertEqual(checked_spans(["あ", "ああ"], tokens),
                         [{"quote": "あ", "span": None}, {"quote": "ああ", "span": None}])

    def test_dictionary_suppresses_only_supported_b_splits(self):
        cases = [
            ("置き土産として作成しました。", "置き 土産", True),
            ("ホテルには露天風呂もありました。", "露天 風呂", True),
            ("三日月が山に沈んだ。", "三 日 月", False),
            ("確かに名刀正宗で切りつけられたような気持ちになります。", "正 宗", False),
            ("日本とブラジルの国共にある滝です。", "国共 に", False),
        ]
        tokenize = sudachi_b(reviewed=True)
        rows = []
        for text, quote, _ in cases:
            _, tokens = boundary_view(prepare_annotation(text, tokenize))
            flags = checked_spans([quote], tokens)
            self.assertIsNotNone(flags[0]["span"], text)
            rows.append({"text": text, "flags": flags})

        suppress_supported_b_splits(rows)
        for row, (text, quote, suppressed) in zip(rows, cases, strict=True):
            with self.subTest(text=text):
                key = "suppressed_dictionary_splits" if suppressed else "flags"
                self.assertEqual([f["quote"] for f in row[key]], [quote])
                self.assertEqual(bool(row["flags"]), not suppressed)
