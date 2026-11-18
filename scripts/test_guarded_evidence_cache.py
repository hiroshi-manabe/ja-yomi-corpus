import unittest
from concurrent.futures import ThreadPoolExecutor

import body_length
import guarded_evidence_cache as reuse


class GuardedCacheTests(unittest.TestCase):
    def test_complete_results_with_independent_public_subsets(self):
        compute = reuse.make_evaluator()
        prose = '秋には林を歩きました。そこには大きな栗の木がありました。森の入り口で道を確認しました。'
        pieces = [body_length.evaluate_document(prose)[0][0]]
        options = [{'withheld_spans': {(p.start, p.end) for p in pieces}},
                   {'is_template': lambda t: '入り口' in t}, {}, {}]
        cases = [(prose, opt) for opt in options] + [('', {}), (prose * 35, {}),
                    ('私は不妊治療を受けています。今日は通院しました。', {})]
        with ThreadPoolExecutor(3) as pool:
            actual = list(pool.map(lambda c: compute(c[0], **c[1]), cases))
        self.assertEqual(actual, [body_length.evaluate_document(text, **opts) for text, opts in cases])

    def test_exception_does_not_leak_evidence_to_a_later_document(self):
        compute = reuse.make_evaluator()

        def fail(_):
            raise RuntimeError('interrupted')

        with self.assertRaisesRegex(RuntimeError, 'interrupted'):
            compute('冬の朝には氷が張りました。川辺を歩きました。公園で白い霜を見つけました。', is_template=fail)
        other = '桜の花が咲きました。川辺を歩きました。木の下で休みました。'
        self.assertEqual(compute(other), body_length.evaluate_document(other))


if __name__ == '__main__':
    unittest.main()
