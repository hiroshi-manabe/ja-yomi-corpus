from collections import Counter
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from bccwj_ruby import alignments, dictionary_readings, load_ruby_dictionary, project
from update_ruby_dictionary import update
from yomi_lexicon import annotation_dictionary


class RubyAlignmentTest(unittest.TestCase):
    def test_visible_kana_anchors(self):
        self.assertEqual(project("未だ","イマダ",Counter()), ("unique",((0,1,"イマ"),)))
        self.assertEqual(project("持ち上げ","モチアゲ",Counter()), ("unique",((0,1,"モ"),(2,3,"ア"))))
        self.assertEqual(project("１つ","ヒトツ",Counter()), ("unique",((0,1,"ヒト"),)))
        self.assertEqual(project("ヶ月","カゲツ",Counter()), ("unique",((1,2,"ゲツ"),)))

    def test_dictionary_ranks_repeated_anchor_with_tie_deferred(self):
        self.assertEqual(project("好き嫌い","スキキライ",Counter())[0],"ambiguous_alignment")
        evidence=Counter({("好","ス"):2,("嫌","キラ"):4})
        self.assertEqual(project("好き嫌い","スキキライ",evidence),
                         ("dictionary_ranked",((0,1,"ス"),(2,3,"キラ"))))

    def test_reviewed_dictionary_surface_can_contain_punctuation(self):
        self.assertEqual(project("「真」実","シンジツ",Counter()),
                         ("visually_reviewed",((1,2,"シン"),(3,4,"ジツ"))))
        self.assertEqual(project("「真」実","マコト",Counter()), ("no_alignment",()))

    def test_alphabetic_readings_and_original_visible_kana(self):
        self.assertEqual(project("Ａ子","エーコ",Counter()), ("visually_reviewed",((0,1,"エー"),(1,2,"コ"))))
        self.assertEqual(project("ＣＯ２","シーオーツー",Counter()), ("unique",((0,3,"シーオーツー"),)))
        self.assertEqual(project("物ほしみ","モノホシミ",Counter()), ("unique",((0,1,"モノ"),)))

    def test_width_variants_share_ruby_rules_without_changing_offsets(self):
        from bccwj_ruby import width_key

        self.assertEqual(width_key("ＡＢＣ１２ｶﾞ　"), "ABC12ガ ")
        self.assertEqual(width_key("①"), "①")
        for surface in ("Ａ子", "A子"):
            self.assertEqual(project(surface,"エーコ",Counter()),
                             ("visually_reviewed",((0,1,"エー"),(1,2,"コ"))))
        self.assertEqual(project("ｶﾞ月","ガゲツ",Counter()), ("unique",((2,3,"ゲツ"),)))

    def test_reviewed_name_spans_and_kana_anchor_variants(self):
        for surface in ("四ツ谷", "四ッ谷"):
            self.assertEqual(project(surface, "よつや", Counter()),
                             ("visually_reviewed", ((0, 1, "ヨ"), (2, 3, "ヤ"))))
        for surface in ("八ツ場", "八ッ場"):
            self.assertEqual(alignments(surface, "やんば"), (((0, 3, "ヤンバ"),),))
        for surface in ("峰ヶ谷", "峰ケ谷"):
            self.assertEqual(project(surface, "ミネガヤ", Counter()),
                             ("unique", ((0, 1, "ミネ"), (2, 3, "ヤ"))))
            self.assertEqual(project(surface, "ミネケヤ", Counter()),
                             ("unique", ((0, 1, "ミネ"), (2, 3, "ヤ"))))
        self.assertEqual(alignments("五ッ谷", "ゴツヤ"), (((0, 1, "ゴ"), (2, 3, "ヤ")),))

    def test_annotation_dictionary_applies_reviewed_kana_corrections(self):
        from sudachipy import SplitMode

        lexicon = annotation_dictionary()
        self.assertEqual(dictionary_readings("名セリフ", lexicon), ("メイセリフ",))
        self.assertEqual(dictionary_readings("名ゼリフ", lexicon), ("メイゼリフ",))
        self.assertEqual(dictionary_readings("或いは", lexicon), ("アルイハ",))
        tokens = lexicon.create().tokenize("八ッ場ダムと八ツ場ダム。", SplitMode.B)
        self.assertEqual([(m.surface(), m.reading_form()) for m in tokens if m.surface().endswith("場")],
                         [("八ッ場", "ヤンバ"), ("八ツ場", "ヤンバ")])

    def test_ruby_dictionary_can_refresh_with_more_words(self):
        with TemporaryDirectory() as scratch:
            output = Path(scratch) / "ruby.jsonl"
            new = Path(scratch) / "words.jsonl"
            row = {"surface": "確認用語カイ", "reading": "カクニンヨウゴカイ"}
            new.write_text(json.dumps(row, ensure_ascii=False) + "\n", encoding="utf-8")
            update(output, [new])
            new.write_text('{"surface":"四ツ谷"}\n', encoding="utf-8")
            update(output, [new])
            index = load_ruby_dictionary(output)
            self.assertEqual(index["確認用語カイ", "カクニンヨウゴカイ"], ((0, 4, "カクニンヨウゴ"),))
            rows = [json.loads(line) for line in output.read_text(encoding="utf-8").splitlines()]
            self.assertIn(dict(surface="四ツ谷", reading="ヨツヤ", status="reviewed",
                               ruby=[[0, 1, "ヨ"], [2, 3, "ヤ"]], supplied=True), rows)
