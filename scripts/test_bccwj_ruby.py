from collections import Counter
import unittest

from bccwj_ruby import project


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
