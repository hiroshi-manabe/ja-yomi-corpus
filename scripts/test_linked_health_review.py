import unittest

from linked_health_review import needs_linked_health_review as refer


class LinkedHealthReview(unittest.TestCase):
    def test_linked_function_loss(self):
        cases = (
            "著者：花の庭。私の旅行ブログです。先月、腕を痛めて曲げ伸ばしができなくなりました。その後の日常生活を記録しています。",
            "著者：空の舟。私のブログです。先日膝を負傷して、数週間歩けなかったことを記録しました。",
            "著者：森の舟。私のブログです。先日膝が腫れ、足で立てなくなりました。",
            "質問者：木の舟。質問と回答。私の足は骨折してから数週間、歩くことができなかった。次の質問は家電の接続についてです。",
        )
        for text in cases:
            self.assertTrue(refer(text), text)

    def test_ordinary_activity_and_public_or_unattributed_examples(self):
        cases = (
            "著者：青の鐘。私のブログです。先日友人から聞きました。「肩が勝手に動いてな。それで皆が驚いてな」と。",
            "著者：花の庭。ランニングのレビューです。昨日、私の膝が少し痛みました。今日はいつも通り走っています。",
            "著者：花の庭。私の練習ブログです。先日足が重くなりました。フォームについて考えます。",
            "著者：花の庭。私の技術ブログです。先日アプリのアイコンを動かすことができなくなりました。腰ベルトとは別の製品です。",
            "質問と回答。私は昨年足をけがして、数週間歩くことができなくなりました。",
            "著者：花の庭。私の小説の主人公は、足を折った後、数週間歩くことができなくなりました。設定を説明します。",
            "著者：花の庭。健康相談への回答です。歩けない場合、足の状態に応じて受診先を選びます。私は一般的に注意されることをまとめました。",
        )
        for text in cases:
            self.assertFalse(refer(text), text)
