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

    def test_private_care_and_accusation_are_linked_to_the_source(self):
        sources = ("入院中の叔母のお見舞いに行きました。今日は花を買いました。",
                   "お知らせです。はるママの持病による発熱が続いています。返信が遅くなります。",
                   "私は頻繁にめまいを感じて、何度も体調を崩しています。今日も休みます。",
                   "書類によると被告の精神鑑定が実施された。さくらさんは実在の事件に言及していた。",
                   "手術後に娘が死亡したことについて、家族が記者会見で発表した。")
        for text in sources:
            n, hidden = check(text)
            self.assertEqual(hidden, set(range(n)), text)
        for text in ("看護研修では入院中の家族に会う場合の手続を説明します。事前に予約してください。",
                     "登場人物の被告が精神鑑定を受けるというフィクションです。物語の背景を解説します。",
                     "教科書では熱中症を予防する方法を学びます。体温調節の仕組みを解説します。",
                     "獣医が愛犬の体調を調べています。動物病院への相談方法を紹介します。"):
            _, hidden = check(text)
            self.assertFalse(hidden, text)

    def test_actual_fertility_treatment_or_patient_testimonials(self):
        for text in ("おはようございます。今日は採卵をしてきました。検査の結果は次回に分かるそうです。",
                     "私は今回、卵巣刺激をしています。翌日は仕事を休みます。",
                     "患 者 さ ん の 声。治療を受けて学校に通えるようになりました。高校生の男子です。"):
            n, hidden = check(text)
            self.assertEqual(hidden, set(range(n)), text)
        for text in ("体外受精では採卵を行います。患者さんが受けられる治療の概要を説明します。",
                     "診療についてのよくあるご質問です。治療を受けた場合の一般的な注意事項をご案内します。",
                     "小説の主人公は採卵をしてきました。架空の物語です。"):
            _, hidden = check(text)
            self.assertFalse(hidden, text)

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
