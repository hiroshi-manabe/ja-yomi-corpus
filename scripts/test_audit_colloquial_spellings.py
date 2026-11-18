import unittest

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
