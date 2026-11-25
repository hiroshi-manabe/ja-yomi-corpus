import unittest

from passage_methods import source_fragments
from surface_polish import CORE, reasons


class SurfacePolishTest(unittest.TestCase):
    def marks(self,s):
        return reasons(s,list(source_fragments(s)))

    def test_quoted_continuation_uses_source_separator_and_reporting_verb(self):
        text='次は帰ろうか？\nって言ったのを覚えています。'
        self.assertEqual(set(self.marks(text)),{0,1})
        for other in ('次は帰ろうか？\nっていうか、まだ早いよ。','次は帰ろうか？\n\nって言ったのを覚えています。'):
            self.assertEqual(self.marks(other),{})
        self.assertEqual(reasons(text,list(source_fragments(text)),{1}),{})

    def test_retain_natural_emotive_ending_and_technical_instruction(self):
        self.assertFalse(self.marks('これでようやく終わりかな～'))
        self.assertFalse(self.marks('検証結果を集計しました（笑）という報告があります。'))
        self.assertFalse(self.marks('圧縮設定で「標準」を選択すると、現在の値を保存できます。'))
        self.assertIn('internal_turn',self.marks('昨日報告しました（笑）計算結果は今日公開します。')[0])

    def test_distinguish_sibling_headings_and_full_numbered_paragraphs(self):
        flagged=self.marks('２ 入学が楽しみか\n３ 体育の授業は好きか\n(4)申請書は窓口で受け付けます。')
        self.assertEqual(flagged[0],{'numbered_heading'})
        self.assertEqual(flagged[2],{'numbered_clause'})
        self.assertFalse(flagged[2]&CORE)

    def test_warranty_particle_rule_uses_support_context(self):
        broken = ('交換をご希望の方はこちら。機器不具合ございましたら、窓口にご連絡ください。'
                  '納品書のご提示必要です。')
        corrected = ('交換をご希望の方はこちら。機器に不具合がございましたら、窓口にご連絡ください。'
                     '納品書のご提示が必要です。')
        self.assertEqual(self.marks(broken), {1: {'warranty_particle'}, 2: {'warranty_particle'}})
        self.assertFalse(self.marks(corrected))
        self.assertFalse(self.marks('納品書のご提示必要です。'))


if __name__=='__main__':unittest.main()
