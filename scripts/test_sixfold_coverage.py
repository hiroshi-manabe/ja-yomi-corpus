import unittest

from sixfold_coverage import EXPRESSION, expression_kind


class SixfoldCoverageTest(unittest.TestCase):
    def test_read_complete_numerals_before_classifying_literal_pair(self):
        sentence = '六倍、五、六倍、三〜六倍、一・〇六倍、十六倍、１６倍、1.6倍、６倍、6倍になる。'
        words = [m[1] for m in EXPRESSION.finditer(sentence)]
        self.assertEqual(words, ['六', '五、六', '三〜六', '一・〇六', '十六', '１６', '1.6', '６', '6'])
        self.assertEqual([expression_kind(w) for w in words if w.endswith('六')],
                         ['exact_six', 'range_or_enumeration', 'range_or_enumeration', 'decimal', 'larger_number'])


if __name__ == '__main__':
    unittest.main()
