from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from yomi_alphabet_intake import alphabet_targets, open_decisions, screen


class AlphabetIntakeTest(unittest.TestCase):
    def test_exempt_units_and_short_runs(self):
        for text in (
            "Aさんとn個を数えた。", "Ａさんにα版を見せる。", "80ｍと160km。", "流量は20 μL/minです。",
            "厚さは10µm。密度はkg/m³で表す。", "単位はHz。", "圧力は1 mmHg。",
            "長さは3 Ymと160km。", "容量は8 GiB。", "測定は3 qPaと4 QPa。",
            "２ｎｄアルバムと21stシーズンを確認した。", "E-3とＴ３を比較した。",
            "Ｎo.145Nのテープです。", "XDとAFを比較した。", "A1 BC、AB-1、I.B.M.と書いた。",
            "B to Bのデモ。", "Wi-Fi機器を買った。", "11ndという表記を使った。",
            "７－Ｅｌｅｖｅｎで買った。", "ＣＤ－ＲＯＭで保存した。", "M-1グランプリを見た。",
            "ギリシャ文字はαβγです。", "表記例はαbCです。", "H2OとF1と3Dを比べた。",
        ):
            with self.subTest(text=text):
                self.assertEqual(alphabet_targets(text), [])

    def test_mixed_sentences_keep_unfamiliar_expressions_in_scope(self):
        for text, expected in (
            ("身長170cmのSt’Peter。", ["St’Peter"]),
            ("パスワードの例はk7NqVです。", ["k7NqV"]),
            ("E-3と RareBrand を比較した。", ["RareBrand"]),
            ("T3.pngを開いた。", ["T3.png"]),
            ("Wi-FiとRareNameを比較した。", ["RareName"]),
            ("参照先は7-Eleven.co.jpと書かれている。", ["Eleven.co.jp"]),
            ("21stGenという名前です。", ["stGen"]),
            ("Ｎo.145NとＡＢＣ123を比べた。", ["ＡＢＣ123"]),
            ("製品名はÉtéです。", ["Été"]),
            ("看板に「Stand in line」とある。", ["Stand in line"]),
        ):
            with self.subTest(text=text):
                self.assertEqual(alphabet_targets(text), expected)

    def test_model_codes_are_screened_even_with_short_latin_runs(self):
        text = "ＳＢ８０ＤＸ、SB-80DX、AB12とX1BCを使用した。"
        self.assertEqual(alphabet_targets(text), ["ＳＢ８０ＤＸ", "SB-80DX", "AB12", "X1BC"])

    @patch("yomi_alphabet_intake.chat_query")
    def test_exempt_sentences_never_call_the_api(self, chat_query):
        result = screen(["Aさんに話した。", "距離は160kmです。", "漢字だけ。", "E-3とT3を比べた。"])
        self.assertEqual(result["asked"], 0)
        self.assertEqual(result["requests"], 0)
        chat_query.assert_not_called()


    @patch("yomi_alphabet_intake.request_judgments")
    def test_decisions_follow_expressions_across_sentences(self, request_judgments):
        sentences = ["説明はExtraNameです。", "JALに乗った。", "それはExtraNameらしい。", "Lobiに入った。"]
        request_judgments.return_value = [
            ("REVIEW", "The use is ambiguous."),
            ("INTEGRATED", "A conventional name."),
        ], {"prompt_tokens": 5}
        with TemporaryDirectory() as directory:
            path = Path(directory) / "intake.sqlite3"
            first = screen(sentences, cache_path=path, query_cache=object())
            self.assertEqual((first["asked"], first["cache_hits"]), (2, 1))
            self.assertEqual([row["skip"] for row in first["rows"]], [True, False, True, False])
            self.assertEqual(first["rows"][0]["label"], "REVIEW")
            self.assertEqual(first["rows"][2]["reason"], first["rows"][0]["reason"])
            with patch("yomi_alphabet_intake.INSTRUCTION", "A revised instruction."):
                second = screen(["Ｌｏｂｉで遊ぶ。", "ＪＡＬの便。", "ＥｘｔｒａＮａｍｅを調べる。"], cache_path=path)
            self.assertEqual((second["asked"], second["cache_hits"], second["requests"]), (0, 3, 0))
            self.assertEqual([row["label"] for row in second["rows"]], ["INTEGRATED", "INTEGRATED", "REVIEW"])
            request_judgments.assert_called_once()

    @patch("yomi_alphabet_intake.request_judgments")
    def test_contiguous_phrase_has_its_own_decision(self, request_judgments):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "intake.sqlite3"
            request_judgments.return_value = [("NOT_INTEGRATED", "An English title.")], {}
            result = screen(["『To Be or Not to Be』を読んだ。"], cache_path=path, query_cache=object())
            self.assertEqual(result["asked"], 1)
            self.assertTrue(result["rows"][0]["skip"])
            self.assertEqual(result["rows"][0]["targets"], ["To Be or Not to Be"])

    @patch("yomi_alphabet_intake.request_judgments")
    def test_short_runs_bypass_an_existing_negative_cache_entry(self, request_judgments):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "intake.sqlite3"
            with closing(open_decisions(path)) as db, db:
                db.execute("INSERT INTO expressions VALUES (?, ?, ?)",
                           ("No.145N", "NOT_INTEGRATED", "A product identifier."))
            result = screen(["Ｎo.145Nのテープです。"], cache_path=path)
        self.assertFalse(result["rows"][0]["skip"])
        self.assertEqual(result["rows"][0]["targets"], [])
        request_judgments.assert_not_called()
