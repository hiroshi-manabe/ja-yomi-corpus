import unittest

import encoding_quality as encoding


class ReversibleEncodingTest(unittest.TestCase):
    def test_roundtrip_corruption_and_japanese_with_foreign_spelling(self):
        lines = ["暖かくなってきたのはうれしいことですが、花粉症の方にとっては憂鬱な季節です。",
                 "今回は花粉症の原因について書いてみたいと思います。",
                 "花粉症の原因は花粉だと思っておられる方が大勢いらっしゃるんですが、実は違います。",
                 "地域の気候を調べながら、生活習慣や運動について考えました。"]
        corrupt = [s.encode("euc_jp").decode("gb18030") for s in lines]
        self.assertTrue(encoding.document_signal('\n'.join(corrupt)))
        self.assertFalse(encoding.document_signal('\n'.join(lines)))
        self.assertFalse(encoding.document_signal(corrupt[0]))
        self.assertFalse(encoding.document_signal("「仓」と「仓库」という簡体字を紹介します。\n" * 5))


if __name__ == '__main__':
    unittest.main()
