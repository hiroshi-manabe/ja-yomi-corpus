import unittest

from yomi_segmentation import sudachi_b, sudachi_b_entries
from yomi_sudachi_merge import compare


class SudachiMergeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tokenize = staticmethod(sudachi_b())
        cls.lookup = staticmethod(sudachi_b_entries(include_a=True))

    def test_iromeku_inflects_without_absorbing_tatsu(self):
        tokenize = sudachi_b(reviewed=True)
        for text, stem, reading in (("色めく", "色めく", "イロメク"), ("色めいた", "色めい", "イロメイ"),
                                    ("色めかない", "色めか", "イロメカ"), ("色めき立つ", "色めき", "イロメキ"),
                                    ("色めき立ってますね。", "色めき", "イロメキ")):
            first = tokenize(text)[0]
            self.assertEqual((first.surface(), first.reading_form(), first.dictionary_form()),
                             (stem, reading, "色めく"))

    def test_reviewed_slang_prefixes_preserve_compounds(self):
        import json
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from sudachipy import SplitMode
        from yomi_lexicon import annotation_dictionary

        entry = dict(surface="激", reading="ゲキ", sudachi=dict(
            connection=5933, cost=7407, pos=["接頭辞", "*", "*", "*", "*", "*"]))
        with TemporaryDirectory() as tmp:
            source = Path(tmp) / "test.json"
            source.write_text(json.dumps([entry, dict(entry, surface="爆", reading="バク")]))
            tokenizer = annotation_dictionary(source=source, directory=Path(tmp)).create(SplitMode.B)
            for text, expected in (("激戦場", ["激戦", "場"]), ("激戦地", ["激戦地"]),
                                   ("激萌え", ["激", "萌え"])):
                self.assertEqual([m.surface() for m in tokenizer.tokenize(text)], expected)
            for surface in ("爆発音", "爆誕", "爆殖", "爆光"):
                self.assertEqual([m.surface() for m in tokenizer.tokenize(surface)], [surface])
            for tail in ("下げ", "上げ"):
                parts = tokenizer.tokenize("爆" + tail)
                self.assertEqual([m.surface() for m in parts], ["爆", tail])
                self.assertEqual(parts[0].part_of_speech()[0], "接頭辞")
            self.assertEqual(tokenizer.tokenize("激萌え")[0].part_of_speech()[0], "接頭辞")

    def trial_surfaces(self, text):
        result = compare(text, self.tokenize, self.lookup)
        return {policy: [r["unit"][2] for r in trial["applied"]] for policy, trial in result["trials"].items()}

    def test_exact_reading_check_blocks_particle_merge_but_misses_voicing(self):
        results = self.trial_surfaces("頚椎椎間板ヘルニアなどを発症しやすい傾向にあります。")
        self.assertIn("椎間板", results["dictionary"])
        self.assertNotIn("椎間板", results["reading"])
        results = self.trial_surfaces("ハフポスト日本版は投稿主に話を聞きました。")
        self.assertIn("主に", results["dictionary"])
        self.assertNotIn("主に", results["reading"])

    def test_context_protects_an_honorific_and_avoids_an_unanchored_name(self):
        results = self.trial_surfaces("早坂さんご一家を迎え、皆さんが持ってきてくれたごちそうもいっぱい。")
        self.assertIn("さんご", results["guarded"])
        self.assertNotIn("さんご", results["contextual"])
        results = self.trial_surfaces("10月27日には、市長名でのお礼状もいただきました。")
        self.assertIn("長名", results["guarded"])
        self.assertIn("市長", results["contextual"])
        self.assertNotIn("長名", results["contextual"])

    def test_a_unit_agreement_distinguishes_conflicts_from_missing_decompositions(self):
        results = self.trial_surfaces("特に放置自転車の問題は、街の景観を損ねるだけでなく。")
        self.assertNotIn("自転車", results["a-pos"])
        self.assertIn("自転車", results["contextual-a-veto"])

        results = self.trial_surfaces("健康保険法、厚生年金保険法及び雇用保険法に定めるところ。")
        self.assertIn("保険法", results["contextual"])
        self.assertNotIn("保険法", results["contextual-a-veto"])

        results = self.trial_surfaces("登壇者は、松本大CEOはじめマネックス証券の方が多かったです。")
        self.assertIn("松本大", results["a-pos"])
        self.assertIn("松本大", results["contextual-a-veto"])
