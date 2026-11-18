import unittest
from types import SimpleNamespace
import directory_boilerplate as rule

class DirectoryTest(unittest.TestCase):
    def test_listing_evidence_and_repeated_copy_are_both_needed(self):
        text='- 会社名\n- 資本金\n最近比較されたサービス\n相見積もりを依頼する\n'
        parts=[SimpleNamespace(text=s) for s in ('工場の自動制御装置を設計しています。',
                                                '比較しておきたい類似サービスも掲載しています。')]
        self.assertEqual(rule.boilerplate_indices(text,parts),{1})
        self.assertFalse(rule.listing_shape('相見積もりや類似サービスを調べました。'))
        self.assertFalse(rule.listing_shape('会社名\n住所\n一度電話してみました。'))
        self.assertFalse(rule.is_directory_copy('湖西市の業者から見積書を取り寄せました。'))
