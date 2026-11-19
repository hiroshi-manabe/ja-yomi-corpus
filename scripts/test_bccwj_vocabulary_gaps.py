import tempfile
import unittest
from collections import Counter
from pathlib import Path

import bccwj_vocabulary_gaps as gaps


class VocabularyWitnessTest(unittest.TestCase):
    def test_normalized_witness_preserves_pos_and_name_status(self):
        # The exact core key is absent. A width-equivalent non-name, a name,
        # and a different POS share the spelling but count in distinct layers.
        keys = [
            ("名詞", False, "Ａ"),
            ("名詞", False, "A"),
            ("名詞", True, "A"),
            ("副詞", False, "A"),
            *(("名詞", False, word) for word in gaps.TRACKED),
        ]

        class Tokenizer:
            def tokenize(self, lines):
                return [((1, 2, 3, 3), 0) for _ in lines]

        tokenizer = Tokenizer()
        tokenizer.keys = keys
        tokenizer.ids = {key: i for i, key in enumerate(keys)}
        core_ids = [0, *range(4, len(keys))]
        counts = Counter(dict.fromkeys(core_ids, 30))
        support = Counter(dict.fromkeys(core_ids, 20))
        last = core_ids[-1]
        counts[last] = 60
        support[last] = 3
        order = gaps.vocab.ranked(counts, tokenizer)
        reference = gaps.Reference(
            counts,
            Counter({t: n * 2 for t, n in counts.items()}),
            support,
            {"OC": counts},
            {"OC": support},
            Counter({t: 2 * (counts[t] - support[t] + 1) for t in core_ids}),
            {},
            {t: i for i, t in enumerate(order, 1)},
            order,
        )
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "numbered.txt"
            path.write_text("1　AとAの文学部。\n", encoding="utf8")
            info = gaps.evaluate(reference, tokenizer, path, expected_size=1)
            repeat = gaps.evaluate(reference, tokenizer, path, expected_size=1, previous={"web": info})
            compared = repeat.pop("comparison_to_earlier")
            self.assertEqual(repeat, info)
            for word in compared["word_counts"]:
                for key in ("web_exact_key_tokens", "web_literal_exact_sentences"):
                    self.assertEqual(word[key]["earlier"], word[key]["current"])
        cases = {row["lemma"]: row for row in info["unobserved_keys_with_at_least_10_core_excerpts"]}
        width = cases["Ａ"]
        self.assertEqual(width["web_exact_key_tokens"], 0)
        self.assertEqual(width["web_nfkc_same_pos_and_proper_tokens"], 1)
        self.assertEqual(width["web_nfkc_same_pos_tokens"], 2)
        self.assertEqual(width["web_nfkc_any_pos_tokens"], 4)
        self.assertEqual(width["web_literal_exact_sentences"], 0)
        self.assertEqual(width["web_literal_nfkc_sentences"], 1)
        self.assertEqual(cases["文学"]["web_literal_exact_sentences"], 1)
        self.assertEqual(cases["文学"]["web_nfkc_any_pos_tokens"], 0)
        self.assertEqual(info["by_reference_excerpt_support"]["20"]["unobserved"], len(core_ids) - 1)
        by_frequency = info["weighted_frequency_50_regardless_of_excerpt_support"]
        self.assertEqual(by_frequency["unobserved_below_sensitivity_excerpt_threshold"], 1)
        one = by_frequency["unobserved_keys"][0]
        self.assertEqual(one["core_excerpts"], 3)
        self.assertEqual(one["largest_single_excerpt_weighted_tokens"], 58)

    def test_literal_counts_overlapping_patterns_once_per_sentence(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "numbered.txt"
            path.write_text("1　文学部と文学部。\n2　国文学。\n", encoding="utf8")
            exact, normalized = gaps.substrings(path, {"文学部", "学部", "文学"})
        self.assertEqual(exact, {"文学部": 1, "学部": 1, "文学": 2})
        self.assertEqual(normalized, exact)


if __name__ == "__main__":
    unittest.main()
