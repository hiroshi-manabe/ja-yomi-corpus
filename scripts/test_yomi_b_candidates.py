"""Check the reviewed spelling list against actual Sudachi B analyses."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from sudachipy import SplitMode

from run_yomi_batch import pinned_b_decisions
from yomi_api_cache import json_bytes
from yomi_b_candidates import (b_decision, b_decisions, b_key, b_partition, entries,
                               lookup_key, provisional_b_forms, provisional_b_parts)
from yomi_lexicon import annotation_dictionary, build_annotation_dictionary


class ReviewedBDictionaryTests(unittest.TestCase):
    def test_dictionary_covers_every_headword_and_tokenization_key(self):
        with patch("yomi_b_candidates.b_decisions", return_value={}):
            dictionary = annotation_dictionary()
        for (surface, reading), (parts, _) in entries().items():
            for word in {surface, lookup_key(surface)}:
                self.assertTrue(any(m.reading_form() == reading and not m.split(SplitMode.B)
                                    for m in dictionary.lookup(word)), (word, reading))
            self.assertEqual(provisional_b_parts(surface, reading), parts if len(parts) > 1 else ())
        for pair in (("頭骸骨", "ズガイコツ"), ("頭骸骨", "トウガイコツ"),
                     ("鶏飯", "ケイハン"), ("歩行虫", "オサムシ"), ("じゃが薯", "ジャガイモ")):
            self.assertEqual(entries()[pair][0], (pair,))
        self.assertFalse(any(reading in {"アサジエ", "ミミヅク"} for _, reading in entries()))

    def test_latin_b_entries_tokenize_across_case_and_width(self):
        with patch("yomi_b_candidates.b_decisions", return_value={}):
            dictionary = annotation_dictionary()
        tokenizer = dictionary.create()
        for initials, tail, kana, context in (
            ("ＴTｔt", "字路", "ティージロ", "信号をまがって{}に入り、"),
            ("ＴTｔt", "字路", "ティージロ", "前野公園前{}）"),
            ("ＩIｉi", "形鋼", "アイガタコウ", "Hまたは{}による案内軌条"),
        ):
            for initial in initials:
                word = initial + tail
                with self.subTest(word=word):
                    tokens = tokenizer.tokenize(context.format(word), SplitMode.B)
                    self.assertIn((word, kana), [(m.surface(), m.reading_form()) for m in tokens])
            for key in (initials[0] + tail, initials[-1] + tail):
                self.assertEqual(sum(m.reading_form() == kana for m in dictionary.lookup(key)), 1, key)

    def test_competing_forms_keep_contextual_readings(self):
        with patch("yomi_b_candidates.b_decisions", return_value={}):
            tokenizer = annotation_dictionary().create()
        for text, word, reading in (
            ("手紙を配った。", "配っ", "クバッ"),
            ("選挙人名簿の登録者数。", "選挙人", "センキョニン"),
            ("突出している。", "突出", "トッシュツ"),
            ("面倒な仕事。", "面倒", "メンドウ"),
            ("化合物を調べた。", "化合物", "カゴウブツ"),
            ("中耳炎はつらい。", "中耳炎", "チュウジエン"),
        ):
            self.assertIn((word, reading), [(m.surface(), m.reading_form())
                                            for m in tokenizer.tokenize(text, SplitMode.B)])

    def test_partition_round_trip_preserves_reading_and_original_width(self):
        for pair, parts in provisional_b_forms().items():
            key, selected = b_decision(*pair, parts)
            self.assertEqual(b_partition(*pair, {key: selected}), list(map(list, parts)))
        pair = "一価関数", "イッカカンスウ"
        with self.assertRaises(ValueError):
            b_decision(*pair, [["一価関", "イッカカン"], ["数", "スウ"]])
        with self.assertRaises(ValueError):
            b_decision(*pair, [["一", "イチ"], ["価関数", "カカンスウ"]])
        self.assertEqual(b_key("I形鋼", "アイガタコウ"), b_key("Ｉ形鋼", "アイガタコウ"))
        self.assertEqual(provisional_b_parts("I形鋼", "アイガタコウ")[0][0], "I")

    def test_split_decisions_become_native_b_splits_and_keep_the_c_word(self):
        pair = "一価関数", "イッカカンスウ"
        with patch("yomi_b_candidates.b_decisions", return_value={}):
            before = build_annotation_dictionary()
            default = annotation_dictionary()
        with patch("yomi_b_candidates.b_decisions", return_value={b_key(*pair): [list(pair)]}):
            self.assertEqual(build_annotation_dictionary(), before)
        cases = [
            (*pair, [["一価", "イッカ"], ["関数", "カンスウ"]]),
            ("一石二鳥", "イッセキニチョウ", [["一石", "イッセキ"], ["二鳥", "ニチョウ"]]),
            ("用心深く", "ヨウジンブカク", [["用心", "ヨウジン"], ["深く", "ブカク"]]),
        ]
        choices = dict(b_decision(*case) for case in cases)
        with patch("yomi_b_candidates.b_decisions", return_value=choices):
            dictionary = annotation_dictionary()
        for word, reading, selected in [*cases, ("用心深い", "ヨウジンブカイ",
                                                 [["用心", "ヨウジン"], ["深い", "ブカイ"]])]:
            def analysis(lexicon, mode):
                return [[m.surface(), m.reading_form()] for m in lexicon.create().tokenize(word, mode)]
            self.assertEqual(analysis(default, SplitMode.B), [[word, reading]])
            self.assertEqual(analysis(dictionary, SplitMode.C), [[word, reading]])
            self.assertEqual(analysis(dictionary, SplitMode.B), selected)
        self.assertEqual([m.reading_form() for m in default.lookup("一価")],
                         [m.reading_form() for m in dictionary.lookup("一価")])

    def test_batch_rounds_keep_their_decisions_and_publication_sees_latest(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            state = root / "state.json"
            with patch("yomi_b_candidates.STATE", state):
                with pinned_b_decisions(root):
                    self.assertEqual(b_decisions(), {})
                current = {"八分音符\tハチブオンプ": [["八分音符", "ハチブオンプ"]]}
                state.write_bytes(json_bytes({"provisional_b_decisions": current}))
                with pinned_b_decisions(root):
                    self.assertEqual(b_decisions(), {})
                self.assertEqual(b_decisions(), current)
