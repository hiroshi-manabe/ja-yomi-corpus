import unittest
from personal_source_review import needs_personal_source_review


class PersonalSourceReviewTests(unittest.TestCase):
    def test_family_health_or_linkable_biography(self):
        for source in (
            '私の日記。祖母は関節痛が悪化して寝込みがちだ。',
            '帰宅後。嫁 足の腱鞘炎が再発。オレも一緒に病院を探した。',
            '私のプロフィール。彼の誕生日は3月7日、私は8月12日生まれ。彼と付き合って二年。',
            '私のプロフィール。7月18日生まれ。彼氏の誕生日は4月2日。付き合って二年になる。',
        ):
            self.assertTrue(needs_personal_source_review(source),source)

    def test_public_fiction_and_general_relationship_controls(self):
        for source in (
            '私たちの地域で行った調査では、一般的に父親が入院した場合は家族相談を利用できる。',
            '私はこの小説の主人公の母が持病の再発に向き合う場面を読み返した。',
            '私の恋人との会話が続きません。ほかの人はどんな話をしているのでしょう。',
            '私が一番好きな日は誕生日です。娘と一緒に誕生会を開きます。',
            '私のブログ。今週は夫と靴を買いに行った。歩きやすい靴を買った。',
        ):
            self.assertFalse(needs_personal_source_review(source),source)
