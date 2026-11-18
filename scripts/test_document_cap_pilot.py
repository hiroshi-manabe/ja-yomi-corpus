import itertools
import math
import unittest
from types import SimpleNamespace

from document_cap_pilot import _log_miss, matched_draws, presence_changes


class DocumentCapTest(unittest.TestCase):
    def test_without_replacement_presence_matches_exhaustive_outcomes(self):
        for n in range(1, 9):
            for hits in range(n + 1):
                for size in range(n + 1):
                    expected = math.comb(n - hits, size) / math.comb(n, size)
                    self.assertAlmostEqual(math.exp(_log_miss(n, hits, size)), expected)

    def test_uniform_and_capped_draws_match_in_size_and_respect_document_bounds(self):
        docs = [SimpleNamespace(ids=range(n)) for n in (2, 3, 10)]
        universe = [(d, i) for d, doc in enumerate(docs) for i in doc.ids]
        cap, uniform = matched_draws(docs, universe, 3, 12)
        self.assertEqual((len(cap), len(uniform)), (8, 8))
        self.assertEqual([sum(d == n for d, _ in cap) for n in range(3)], [2, 3, 3])
        self.assertEqual(len(set(uniform)), 8)
        self.assertEqual((cap, uniform), matched_draws(docs, universe, 3, 12))

    def test_fixed_frame_form_probability_is_not_the_global_sentence_rate(self):
        docs = []
        for items in (["甲"]*5 + ["乙"], ["乙"], ["乙"]):
            docs.append(SimpleNamespace(ids=range(len(items)), spelling=[({x}, set(), set()) for x in items]))
        info = presence_changes(docs, 1, 3, [{"甲", "乙"}, set(), set()])["kanji"]
        probabilities = {form: (p, u) for form, _, p, u in info["largest_drops"]}
        self.assertAlmostEqual(probabilities["甲"][0], 5/6, places=3)
        expected = 1 - 1 / len(list(itertools.combinations(range(8), 3)))
        self.assertAlmostEqual(probabilities["甲"][1], expected, places=3)
        self.assertEqual(probabilities["乙"][0], 1)


if __name__ == "__main__":
    unittest.main()
