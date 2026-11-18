import hashlib
import json
from pathlib import Path
import unittest

from selection_manifest import canonical

from audit_colloquial_spellings import labels


class ColloquialSpellingTest(unittest.TestCase):
    def test_dictionary_spelling_and_expressive_role_have_separate_counts(self):
        self.assertIn("contains_small_tsu", labels("駅に行った。"))
        self.assertNotIn("small_tsu_at_end", labels("駅に行った。"))
        self.assertIn("small_tsu_at_end", labels("「待ってっ！」"))
        self.assertIn("contains_kanji_laugh", labels("笑顔で迎えた。"))
        self.assertNotIn("parenthesized_laughter", labels("笑顔で迎えた。"))
        self.assertIn("parenthesized_laughter", labels("そうかな（笑）。"))
        self.assertIn("terminal_laughter_w", labels("そうかなｗｗ"))
        self.assertNotIn("terminal_laughter_w", labels("view"))

    def test_tail_can_have_trailing_laughter_punctuation_or_closing_quotes(self):
        self.assertIn("small_tsu_at_end", labels("「いいもの見つけたっ！」（笑）"))
        self.assertIn("hiragana_plus_length_mark_at_end", labels("そうですよ～（笑）。"))
        self.assertIn("hiragana_plus_small_vowel_at_end", labels("やったよなぁｗｗ。"))
        self.assertNotIn("hiragana_plus_small_vowel_at_end", labels("やったよなぁと思う。"))

    def test_reviewed_evidence_and_aggregate_replay_agree(self):
        docs = Path(__file__).resolve().parents[1] / "docs"
        candidates = json.loads((docs / "colloquial-ending-candidates.json").read_bytes())
        replay = json.loads((docs / "colloquial-ending-candidate-replay.json").read_bytes())
        self.assertEqual(replay["evidence_sha256"], hashlib.sha256(canonical(candidates)).hexdigest())
        self.assertEqual(replay["assembly_verified"], len(candidates["entries"]))
        for form, n in replay["forms"].items():
            entries = [item for item in candidates["entries"] if item["spoken_ending"] == form]
            self.assertEqual(len(entries), n)
            self.assertEqual(len({i["source_site_sha256"] for i in entries}), replay["sites_per_form"][form])
            self.assertTrue(all(i["whole_source_review"] == "accepted" for i in entries))

    def test_an_interjection_before_an_internal_comma_differs_from_a_sentence_ending(self):
        self.assertIn("hiragana_plus_length_mark_before_pause", labels("いやぁ～、よく働いた。"))
        self.assertNotIn("hiragana_plus_length_mark_at_end", labels("いやぁ～、よく働いた。"))
        self.assertIn("small_tsu_before_pause", labels("えっ、今ですか？"))
        self.assertNotIn("small_tsu_at_end", labels("えっ、今ですか？"))

    def test_lengthening_excludes_normal_loanword_end_and_punctuation_ignores_closing_quote(self):
        self.assertIn("hiragana_plus_length_mark_at_end", labels("そうかな〜？"))
        self.assertIn("hiragana_plus_small_vowel_at_end", labels("そうかなぁ。"))
        self.assertNotIn("hiragana_plus_length_mark_at_end", labels("メーカー。"))
        self.assertIn("question_exclamation_before_close_quote", labels("「どうしたの？」"))
        self.assertIn("question_end", labels("「どうしたの？」"))
        self.assertNotIn("question_end", labels("「どうしたの？」と聞いた。"))


if __name__ == "__main__":
    unittest.main()
