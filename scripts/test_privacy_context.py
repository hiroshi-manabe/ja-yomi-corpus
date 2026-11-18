import unittest

from passage_methods import source_fragments
from privacy_context import withheld_fragment_indices


def check(source):
    pieces = list(source_fragments(source))
    return len(pieces), withheld_fragment_indices(source, pieces)


class PrivacyContextTests(unittest.TestCase):
    def test_named_private_disclosure_and_distant_kana_profile(self):
        gap = "庭の様子を紹介します。今日は外で写真を撮りました。" * 30
        for private in ("その後、書類送検となりました。", "その後、身柄を拘束されました。"):
            n, hidden = check("ニックネーム：みなみ。日々の記録です。" + gap + private)
            self.assertEqual(hidden, set(range(n)))
        n, hidden = check("はるみさんが交際相手から性的な要求を受けたと書いています。後日も連絡が来ました。")
        self.assertEqual(hidden, set(range(n)))

    def test_health_questions_and_precise_private_bio(self):
        n, hidden = check("質問者からの相談内容です。先週から症状が続いています。"
                          "昨日に薬を処方してもらいました。今後はどうしたらよいですか。")
        self.assertEqual(hidden, set(range(n)))
        n, hidden = check("プロフィール：かえでさん。1995年2月3日生まれ。地元の高等学校を卒業しました。")
        self.assertEqual(hidden, set(range(n)))
        n, hidden = check("同じような経験があるので私の体験を書きます。手取り額では暮らしが厳しいと感じました。")
        self.assertEqual(hidden, set(range(n)))

    def test_minor_and_personal_measurement_account(self):
        for text in ("私は高校生です。湿疹が出てきて何年も悩んでいます。塗り薬を続けています。",
                     "私は毎朝記録しています。基礎体温は36.75度でした。薬も服用中です。"):
            n, hidden = check(text)
            self.assertEqual(hidden, set(range(n)))
        n, hidden = check("中学校の保健の授業では月経周期と体温の関係を学びます。基礎体温の測り方を紹介します。")
        self.assertFalse(hidden)

    def test_general_medical_sexual_culture_and_official_accounts(self):
        for text in (
                "医療統計を確認します。薬の処方について一般的に使われる指針です。",
                "性行為と同意について解説します。支援窓口も紹介します。",
                "小説に登場するふみさんが交際について語る場面です。作中では性体験を回想します。",
                "市長が身柄を拘束されたと議会で公表されました。声明は午後に発表されました。",
                "俳優の出演作品を紹介します。みなとさんは1995年2月3日生まれ。大学を卒業して俳優になりました。"):
            _, hidden = check(text)
            self.assertFalse(hidden, text)

    def test_fiction_or_public_official_does_not_override_another_private_party(self):
        for opening in ("人気小説を読んで感想を書きました。", "市長の記者会見を見ました。"):
            n, hidden = check(opening + "同級生が性的な要求を受けました。")
            self.assertEqual(hidden, set(range(n)))


if __name__ == "__main__":
    unittest.main()
