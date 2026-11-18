import importlib.util
import unittest

from semantic_prefilter import SeedPrefilter


@unittest.skipUnless(importlib.util.find_spec('ahocorasick_rs'), 'optional shortlist dependency')
class SeedPrefilterTest(unittest.TestCase):
    def test_independent_source_and_reference_evidence(self):
        initials = ('利益率を上げる方法', '審査機関の働き', '申請書を整える')
        screen = SeedPrefilter({10: initials, 20: ('審査機関の働き',)}, width=5)
        padding = '。' * 24
        self.assertEqual(screen.evidence(padding.join([initials[0]] * 3)), {10: 1})
        self.assertEqual(screen.evidence(padding.join(initials)), {10: 2})
        self.assertEqual(screen.evidence(initials[1]), {})

    def test_short_source_match_cannot_supply_multiple_witnesses(self):
        screen = SeedPrefilter({10: ('銀行審査の機能', '審査の機能改善')}, width=5)
        self.assertEqual(screen.evidence('銀行審査の機能改善'), {10: 1})


if __name__ == '__main__':
    unittest.main()
