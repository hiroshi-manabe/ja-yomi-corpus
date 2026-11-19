import unittest

from verify_selected_katakana_run import literal_runs


class ExactKatakanaRunTests(unittest.TestCase):
    def test_original_and_selected_boundaries(self):
        term = 'テクノロジー'
        for left in ('', '新', '・', '「', '型の', 'ア', 'ｱ', 'ー', '゙'):
            for right in ('', 'と', '」', '・', 'ズ', 'ー', 'ｽﾞ'):
                original = left + term + right
                expected = left in ('', '新', '・', '「', '型の') and right in ('', 'と', '」', '・')
                with self.subTest(left=left, right=right):
                    self.assertEqual(literal_runs(term, term, original, len(left)), int(expected))

    def test_repeated_and_unnormalized(self):
        original = 'テクノロジーとﾃｸﾉﾛｼﾞｰ、テクノロジー。'
        self.assertEqual(literal_runs('テクノロジー', original, original, 0), 2)
        self.assertEqual(literal_runs('ﾃｸﾉﾛｼﾞｰ', original, original, 0), 1)


if __name__ == '__main__':
    unittest.main()
