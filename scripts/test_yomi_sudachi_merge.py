import unittest

from yomi_segmentation import sudachi_b, sudachi_b_entries
from yomi_sudachi_merge import compare


class SudachiMergeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tokenize = staticmethod(sudachi_b())
        cls.lookup = staticmethod(sudachi_b_entries())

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
