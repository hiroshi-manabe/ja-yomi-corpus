import unittest
from youth_source_review import needs_youth_privacy_review


class YouthFormatTests(unittest.TestCase):
    def test_linkable_personal_correspondence(self):
        base = '中学生です。私は同じ部活の先輩に片思いをしています。どうすればいいでしょう。'
        self.assertFalse(needs_youth_privacy_review(base))
        self.assertTrue(needs_youth_privacy_review('投稿者：匿名のハンドル。' + base))
        self.assertTrue(needs_youth_privacy_review('質問者：学生です。高校生の男子です。同じクラスの好きな子と話せません。みんなはどう思いますか。'))

    def test_general_and_fictional_controls(self):
        for s in (
            '中学生の恋愛相談です。部活が忙しいときにどうすればいいか、一般的な考え方を紹介します。',
            'プロフィールでは好きな小説を紹介しています。私も部活をしていました。',
            '私は高校の先輩と付き合っています。これは関係者の公開の結婚発表です。',
            '漫画の主人公が同級生への恋愛相談を書きます。質問者：私は高校の先輩にどう思われているのかな。',
            '投稿者：管理人。中学時代に使った楽器です。同級生向けに、どうすればいいか説明します。',
            '高校生同士の恋人は、同意と境界線について話し合うことが大切です。',
        ):
            self.assertFalse(needs_youth_privacy_review(s), s)
