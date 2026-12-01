import unittest

from document_line_wrap import SUDACHI_INPUT_LIMIT, detect, has_joined_token, tokenizer
from interword_space import restores_word


class DocumentLineWrapTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tokenize = staticmethod(tokenizer())

    def test_dangling_fragment_reconstructs_one_dictionary_word(self):
        for newline in ("\n", "\r\n"):
            with self.subTest(newline=newline):
                text = "先生の説明を聞きながらずっと一生懸" + newline + "命に書き写していた。"
                self.assertEqual(detect(text, self.tokenize)["split_word"], [dict(line=1, word="一生懸命")])
                self.assertTrue(has_joined_token(text))

    def test_join_only_eligible_adjacent_japanese_characters(self):
        for text in ("ノウ\nハウを活かす。", "メニュー\nカニピラフ", "そう思い、\n記事を書いた。",
                     "書込番号：7010805\n0点", "一生懸\n\n命に書く。"):
            with self.subTest(text=text):
                self.assertFalse(has_joined_token(text))

    def test_checks_eligible_breaks_near_both_ends_of_oversized_document(self):
        body = "ここは長い文書です。\n" * (SUDACHI_INPUT_LIMIT // 20)
        split = "資料の整理を一生懸\n命に続けた。\n"
        self.assertFalse(has_joined_token(body))
        self.assertTrue(has_joined_token(split + body))
        self.assertTrue(has_joined_token(body + split))

    def test_newlines_and_spaces_share_the_verb_ending_check(self):
        for left, right, expected in (
            ("子どもを走ら", "せないようにした。", True),
            ("子どもを食べさせ", "ました。", True),
            ("売買さ", "れる場合があります。", True),
            ("子どもは", "走らせなかった。", False),
            ("使って", "ください。", False),
            ("東京都", "武蔵野市です。", False),
        ):
            with self.subTest(left=left, right=right):
                self.assertEqual(has_joined_token(left + "\n" + right), expected)
                self.assertEqual(restores_word(left + " " + right), expected)

    def test_blank_line_and_complete_sentences_are_barriers(self):
        text = "先生の説明を聞きながらずっと作業した。\n翌日は朝から作業した。\n\n資料を受け取った。"
        self.assertEqual(detect(text, self.tokenize), {})
        self.assertEqual(detect("先生の説明を聞きながらずっと一生懸\n\n命に書き写していた。", self.tokenize), {})

    def test_multiple_clause_continuations_work_at_different_widths(self):
        text = ("早めに会場を下見しておきたかったので、\n"
                "入り口から受付までの距離を測りながら、\n"
                "近くの机の位置も変えてもらえるか聞き、\n"
                "係の人が実際の案内手順を見せてくれたので、\n"
                "当日は落ち着いて来場者を迎えることができた。")
        self.assertEqual(detect(text, self.tokenize)["repeated_continuations"], [1, 2, 3, 4])

    def test_repeated_list_lines_do_not_establish_sentence_continuation(self):
        text = "\n".join(f"●第{i}回 あたたかい料理の作り方について" for i in range(1, 8))
        self.assertEqual(detect(text, self.tokenize), {})


if __name__ == "__main__":
    unittest.main()
