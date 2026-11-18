import unittest

from correspondence_review import referrals


class SourceReferrals(unittest.TestCase):
    def test_first_person_correspondence_with_linkage(self):
        self.assertEqual(referrals('解決済みの質問。中学生女子です。この頃ずっと肌に痛みがあります。'),
                         {'youth_first_person_health'})
        self.assertEqual(referrals('投稿者：星の絵。中学二年生です。同じ部活の先輩に言えず、誰にも相談できません。'),
                         {'youth_personal_correspondence'})
        self.assertFalse(referrals('相談員の回答です。中学生には肌に痛みが出ることがあります。一般的な症状を説明します。'))
        self.assertFalse(referrals('解決済み。高校生です。数学の宿題が難しくて困っています。'))
        self.assertFalse(referrals('質問一覧。この小説の主人公の台詞：中学生女子です。最近肌に痛みが出ます。'))
        self.assertFalse(referrals('高校生です。最近腕が痛いです。'))

    def test_actual_self_affiliation_requires_private_link(self):
        self.assertEqual(referrals('投稿者：青の花。私は地域の政党の党員です。'),
                         {'profiled_self_affiliation'})
        self.assertEqual(referrals('私のプロフィール：日記を書いています。わたしは成人してから仏教に改宗しました。'),
                         {'profiled_self_affiliation'})
        for s in ('政治について私の意見を述べます。当事者の多様性を考えました。',
                  '筆者紹介：記者です。与党の党員数が公表された。私は政策の必要性を認めます。',
                  '投稿者：池の鳥。漫画の登場人物のセリフとして「私は信徒です」と書かれています。',
                  '投稿者：公報。私は党員として活動しています。県議会議員として立場を説明します。',
                  '投稿者：自己紹介。私は党員ではありません。',
                  '私はムスリムです。これは一般向けの公開インタビューです。'):
            self.assertFalse(referrals(s), s)
