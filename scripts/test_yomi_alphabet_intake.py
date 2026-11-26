from pathlib import Path
from tempfile import TemporaryDirectory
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


    @patch.dict("os.environ", {"OPENAI_API_KEY": "test-key"})
    @patch("yomi_alphabet_intake.request_judgments")
    def test_skip_policy_and_cache_reuse(self, request_judgments):
        sentences = ["Lobiに入った。", "JALに乗った。", "別の文のLobi。", "Lobiに入った。", "Aさんです。"]
        request_judgments.return_value = [
            ("REVIEW", "The use is ambiguous."),
            ("INTEGRATED", "A conventional name."),
            ("NOT_INTEGRATED", "A string used as a name."),
        ], {"prompt_tokens": 5}
        with TemporaryDirectory() as directory:
            path = Path(directory) / "intake.sqlite3"
            first = screen(sentences, cache_path=path)
            self.assertEqual(first["asked"], 3)
            self.assertEqual(first["cache_hits"], 0)
            self.assertEqual([row["skip"] for row in first["rows"]], [True, False, True, True, False])
            self.assertEqual(first["rows"][0]["label"], "REVIEW")
            self.assertEqual(first["rows"][3]["reason"], first["rows"][0]["reason"])
            second = screen(list(reversed(sentences)), cache_path=path)
            self.assertEqual((second["asked"], second["cache_hits"], second["requests"]), (0, 4, 0))
            self.assertTrue(all(row.get("from_cache") for row in second["rows"] if row["targets"]))
            request_judgments.assert_called_once()

            with patch("yomi_alphabet_intake.INSTRUCTION", "A revised instruction."):
                request_judgments.return_value = [("INTEGRATED", "A conventional name.")], {}
                changed_prompt = screen(sentences[:1], cache_path=path)
            self.assertEqual(changed_prompt["asked"], 1)
            self.assertFalse(changed_prompt["rows"][0]["skip"])
