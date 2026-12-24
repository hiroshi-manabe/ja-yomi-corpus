from contextlib import closing
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from yomi_alphabet_intake import alphabet_targets, expression_key, open_decisions, screen


class AlphabetIntakeTest(unittest.TestCase):
    def test_exempt_units_and_short_runs(self):
        for text in (
            "Aさんとn個を数えた。", "Ａさんにα版を見せる。", "80ｍと160km。", "流量は20 μL/minです。",
            "厚さは10µm。密度はkg/m³で表す。", "単位はHz。", "圧力は1 mmHg。",
            "長さは3 Ymと160km。", "容量は8 GiB。", "測定は3 qPaと4 QPa。",
            "２ｎｄアルバムと21stシーズンを確認した。", "E-3とＴ３を比較した。",
            "Ｎo.145Nのテープです。", "XDとAFを比較した。", "A1 BC、AB-1、I.B.M.と書いた。",
            "e-learningを導入した。", "G-SHOCKを買った。",
            "B to Bのデモ。", "Wi-Fi機器を買った。", "11ndという表記を使った。",
            "７－Ｅｌｅｖｅｎで買った。", "ＣＤ－ＲＯＭで保存した。", "M-1グランプリを見た。",
            "APIとＰＤＦを使った。", "『To Be or Not to Be』を読んだ。", "製品名はÉtéです。", "T3.pngを開いた。",
            "ギリシャ文字はαβγです。", "表記例はαbCです。", "H2OとF1と3Dを比べた。",
        ):
            with self.subTest(text=text):
                self.assertEqual(alphabet_targets(text), [])

    def test_mixed_sentences_keep_unfamiliar_expressions_in_scope(self):
        for text, expected in (
            ("身長170cmのSt’Peter。", ["St’Peter"]),
            ("パスワードの例はk7NqVです。", ["k7NqV"]),
            ("E-3と RareBrand を比較した。", ["RareBrand"]),
            ("T3.jpegを開いた。", ["T3.jpeg"]),
            ("Wi-FiとRareNameを比較した。", ["RareName"]),
            ("参照先は7-Eleven.co.jpと書かれている。", ["Eleven.co.jp"]),
            ("21stGenという名前です。", ["stGen"]),
            ("Ｎo.145NとＡＢＣ123を比べた。", ["ＡＢＣ123"]),
            ("製品名はÉtudeです。", ["Étude"]),
            ("看板に「Stand in line」とある。", ["Stand in line"]),
        ):
            with self.subTest(text=text):
                self.assertEqual(alphabet_targets(text), expected)

    def test_model_codes_are_screened_even_with_short_latin_runs(self):
        text = "ＳＢ８０ＤＸ、SB-80DX、AB12とX1BCを使用した。"
        self.assertEqual(alphabet_targets(text), ["ＳＢ８０ＤＸ", "SB-80DX", "AB12", "X1BC"])

    @patch("yomi_alphabet_intake.chat_query")
    def test_exempt_sentences_never_call_the_api(self, chat_query):
        result = screen(["Aさんに話した。", "距離は160kmです。", "APIとＰＤＦ。", "E-3とT3を比べた。"])
        self.assertEqual(result["asked"], 0)
        self.assertEqual(result["requests"], 0)
        chat_query.assert_not_called()


    @patch("yomi_alphabet_intake.request_judgments")
    def test_decisions_follow_expressions_across_sentences(self, request_judgments):
        sentences = ["説明はExtraNameです。", "JetAirに乗った。", "それはExtraNameらしい。", "Lobiに入った。"]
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
                second = screen(["Ｌｏｂｉで遊ぶ。", "ＪｅｔＡｉｒの便。", "ＥｘｔｒａＮａｍｅを調べる。"], cache_path=path)
            self.assertEqual((second["asked"], second["cache_hits"], second["requests"]), (0, 3, 0))
            self.assertEqual([row["label"] for row in second["rows"]], ["INTEGRATED", "INTEGRATED", "REVIEW"])
            request_judgments.assert_called_once()

    @patch("yomi_alphabet_intake.request_judgments")
    def test_contiguous_phrase_has_its_own_decision(self, request_judgments):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "intake.sqlite3"
            request_judgments.return_value = [("NOT_INTEGRATED", "An English title.")], {}
            result = screen(["『Stand in line』を読んだ。"], cache_path=path, query_cache=object())
            self.assertEqual(result["asked"], 1)
            self.assertTrue(result["rows"][0]["skip"])
            self.assertEqual(result["rows"][0]["targets"], ["Stand in line"])

    def test_reading_cues_get_context_keys(self):
        for text in (
            "Helios（ヘリオス）です。", "「Helios」（ヘリオス）です。", "ヘリオス(Helios)です。",
            "Helios ヘリオスを掲載した。", "Heliosは「へりおす」と読みます。",
            "「Helios」という名前は「日（ひ）」に由来。", "Heliosとはヘリオスの名前だそうです。",
            "Heliosの読みはヘリオスです。", "Helios（読み：ヘリオス）です。",
        ):
            with self.subTest(text=text):
                self.assertNotEqual(expression_key("Helios", text), "Helios")
        self.assertEqual(expression_key("Ｈｅｌｉｏｓ", "Ｈｅｌｉｏｓ です。"), "Helios")
        self.assertNotEqual(expression_key("Helios", "Helios（ヘリオス）です。"),
                            expression_key("Helios", "Helios（ヒーリオス）です。"))

    @patch("yomi_alphabet_intake.request_judgments")
    def test_contextual_and_plain_verdicts_do_not_share_legacy_cache(self, request_judgments):
        plain = "店名はExtraNameです。"
        glossed = "店名はExtraName（エクストラネーム）です。"
        request_judgments.return_value = [
            ("INTEGRATED", "The sentence supplies the reading."),
            ("REVIEW", "The bare label is unclear."),
        ], {}
        with TemporaryDirectory() as directory:
            path = Path(directory) / "intake.sqlite3"
            with closing(sqlite3.connect(path)) as db, db:
                db.execute("CREATE TABLE expressions (expression TEXT PRIMARY KEY, label TEXT, reason TEXT)")
                db.execute("INSERT INTO expressions VALUES ('ExtraName', 'NOT_INTEGRATED', 'Old verdict')")
            first = screen([glossed, plain], cache_path=path, query_cache=object())
            self.assertEqual([row["label"] for row in first["rows"]], ["INTEGRATED", "REVIEW"])
            self.assertEqual([row["judgments"][0]["contextual_cache"] for row in first["rows"]], [True, False])
            self.assertEqual(first["cache_hits"], 0)
            second = screen([plain, glossed], cache_path=path)
            self.assertEqual([row["label"] for row in second["rows"]], ["REVIEW", "INTEGRATED"])
            self.assertEqual(second["cache_hits"], 2)
            request_judgments.assert_called_once()

    @patch("yomi_alphabet_intake.request_judgments")
    def test_short_runs_bypass_an_existing_negative_cache_entry(self, request_judgments):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "intake.sqlite3"
            with closing(open_decisions(path)) as db, db:
                db.execute("INSERT INTO readability_expressions VALUES (?, ?, ?)",
                           ("ABC", "NOT_INTEGRATED", "An opaque abbreviation."))
            result = screen(["ＡＢＣのテープです。"], cache_path=path)
        self.assertFalse(result["rows"][0]["skip"])
        self.assertEqual(result["rows"][0]["targets"], [])
        request_judgments.assert_not_called()
