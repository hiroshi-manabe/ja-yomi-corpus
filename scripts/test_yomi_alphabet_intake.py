import unittest
from unittest.mock import patch

from yomi_alphabet_intake import alphabet_targets, screen


class AlphabetIntakeTest(unittest.TestCase):
    def test_exempt_units_and_single_letters(self):
        for text in (
            "Aさんとn個を数えた。", "Ａさんにα版を見せる。", "80ｍと160km。", "流量は20 μL/minです。",
            "厚さは10µm。密度はkg/m³で表す。", "単位はHz。", "圧力は1 mmHg。",
            "長さは3 Ymと160km。", "容量は8 GiB。", "測定は3 qPaと4 QPa。",
        ):
            with self.subTest(text=text):
                self.assertEqual(alphabet_targets(text), [])

    def test_mixed_sentences_keep_unfamiliar_expressions_in_scope(self):
        for text, expected in (
            ("身長170cmのSt’Peter。", ["St’Peter"]),
            ("Aさんが20cmのWi-Fi機器を買った。", ["Wi-Fi"]),
            ("B to Bのデモ。", ["to"]),
            ("パスワードの例はk7NqVです。", ["k7NqV"]),
            ("A-1という名前です。", ["A-1"]),
            ("I.B.M.と書いてある。", ["I.B.M"]),
            ("看板に「Stand in line」とある。", ["Stand", "in", "line"]),
        ):
            with self.subTest(text=text):
                self.assertEqual(alphabet_targets(text), expected)

    @patch("yomi_alphabet_intake.urlopen")
    def test_exempt_sentences_never_call_the_api(self, urlopen):
        result = screen(["Aさんに話した。", "距離は160kmです。", "漢字だけ。"])
        self.assertEqual(result["asked"], 0)
        self.assertEqual(result["requests"], 0)
        urlopen.assert_not_called()
