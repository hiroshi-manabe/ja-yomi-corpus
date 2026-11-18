import unittest

from source_qualification import qualifies_source


class QualificationTests(unittest.TestCase):
    def test_indirect_clinical_and_account_sources(self):
        examples = (
            '整骨院に届いたお客様の感想です。研究結果の説明も掲載します。'
            '離れたところに特定の産後の施術経過を書きました。',
            '掲載者は名無しです。処方について寄せられた相談を紹介します。',
            '持病の血液検査を受けに行きました。日記には仕事の話も載せています。',
            '精神科のおすすめを調べました。自分も毎週通っています。',
            '最新の統計も紹介します。この施設の夜勤職員に感染が判明しました。',
            '法律雑誌のドラマ評です。同級生の刑事事件についても聞き取りました。',
            '治療後の経過をまとめています。今日はうまくいきました。',
            '遠方の親友から聞いた性的指向の話をまとめた。',
        )
        for example in examples:
            with self.subTest(example=example):
                self.assertFalse(qualifies_source(example))

    def test_genuine_general_and_cultural_material_can_stay(self):
        for example in (
            '患者数の全国統計を公表した。人口全体に占める割合を図に示す。',
            '妊娠中の検診制度の対象を全国で広げる法案が可決された。',
            '小説の登場人物が性自認について語る。作中では情景を丁寧に描く。',
            '国会が刑事事件の裁判手続を審議し、法案を可決した。',
            '研究所が動物病院と感染予防のメカニズムを発表した。',
            '私がこの短編を初めて読んだのは去年の春だ。',
        ):
            with self.subTest(example=example):
                self.assertTrue(qualifies_source(example))
