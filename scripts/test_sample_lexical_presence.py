import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import sample_lexical_presence as study


class PresenceTest(unittest.TestCase):
    def test_overlaps_multiple_pages_and_missing_exact_identities(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "ref"
            dictionary = {"test": 1}
            terms = sorted([["東京", [["名詞", True, 20, 40]]],
                            ["東京都", [["名詞", True, 10, 20]]],
                            ["水", [["名詞", False, 20, 40]]],
                            ["氷", [["名詞", False, 10, 20]]]])
            reference = {"format": study.FORMAT, "minimum_excerpts": study.MIN_EXCERPTS,
                         "terms": terms, "core_sha256": "test",
                         "dictionary_sha256": hashlib.sha256(study.canonical(dictionary)).hexdigest()}
            path.write_bytes(study.canonical(reference))
            scanner = study.Scan(path)
            scanner.observe_raw("東京都で水を買う。東京都。")
            scanner.observe_raw("東京に行く。")
            joined = study.merge([scanner.summary()], [(1, "東京都。"), (1, "東京都。")], path=path)
            counts = {term: [raw, pages, centers] for term, _, raw, pages, centers in joined["terms"]}
            self.assertEqual(counts, {"東京": [2, 1, 2], "東京都": [1, 1, 2], "水": [1, 0, 0], "氷": [0, 0, 0]})
            ref = study.matcher(path)
            compact = study.counts_only(joined, ref)
            strata = {str(n): sum(row[1][0][2] >= n for row in terms) for n in (10, 20, 30, 50, 100)}
            # Simulate word-identity gaps in an independent tokenizer. 東京 remains a substring.
            missing = [{"lemma": t, "pos": pos, "proper_noun": proper, "core_excerpts": n,
                        "core_weighted_tokens": w / 2, "web_literal_exact_sentences": counts[t][2],
                        "category": "fixture", "web_exact_key_tokens": 0}
                       for t, [(pos, proper, n, w)] in terms]
            gaps = {"reference_sha256": "test", "mecab": dictionary,
                    "core": {"distinct_types_by_minimum_excerpt_support": strata},
                    "web": {"numbered_file_sha256": "test", "unobserved_keys_with_at_least_10_core_excerpts": missing,
                            "by_reference_excerpt_support": {k: {"unobserved": n} for k, n in strata.items()}}}
            receipt = {"text_file_sha256": "test", "counts": {"pages": 2}, "written_sentences": 2,
                       "written_pages": 1, "shards": 1, "groups": 1}
            result = study.compare(compact, ref, gaps, receipt)
            self.assertEqual(result["by_reference_excerpt_support"]["10"]["missing_breakdown"],
                             {"literal_absent_from_raw_pages": 1, "literal_only_in_original_pages": 1,
                              "literal_still_in_selected_centers": 2})
            with self.assertRaisesRegex(ValueError, "differs"):
                study.compare(compact, ref, gaps, {**receipt, "text_file_sha256": "different"})
            with self.assertRaisesRegex(ValueError, "contained"):
                study.merge([scanner.summary()], [(9, "氷。")], path=path)


if __name__ == "__main__":
    unittest.main()
