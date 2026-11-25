"""Regression coverage for experimental spam exclusion and its audit gates."""

import unittest

from audit_spam_families import source_pairs
from spam_coverage_gate import document_reason, mismatched_locality, pair_overlays
from validate_spam_coverage import lower_bound


class CoverageGateTest(unittest.TestCase):
    def test_commercial_content_with_absent_city_in_route(self):
        text = "無料で相談できます。人気のプランの評判や契約、料金も比べて選びましょう。"
        self.assertTrue(mismatched_locality(text, "https://example.test/埼玉県/小川町/"))
        self.assertFalse(mismatched_locality("小川町の" + text, "https://example.test/埼玉県/小川町/"))
        self.assertFalse(mismatched_locality(text, "https://example.test/東京都/小川町/"))

    def test_independent_rewrites_mark_only_source_spans(self):
        a = "新しい書籍を今すぐ購入して読書を楽しむことができます。"
        b = "新しい雑誌を今すぐ購入して読書を楽しむことができます。"
        match = {"a": {"row": 1, "host": "a.test"}, "b": {"row": 2, "host": "b.test"},
                 "witnesses": [[10, 20, "新しい書籍をお得に購入できます。",
                                "新しい雑誌をお得に購入できます。", []]]}
        spans = pair_overlays([match])
        self.assertEqual(spans[1], {(10, 10 + len(match["witnesses"][0][2]))})
        self.assertEqual(spans[2], {(20, 20 + len(match["witnesses"][0][3]))})
        self.assertFalse(pair_overlays([dict(match, b={"row": 2, "host": "a.test"})]))
        self.assertIsNone(document_reason(a))
        self.assertIsNone(document_reason(b))

    def test_multiple_sites_can_corroborate_short_campaign_pages(self):
        first = "会員へのお得なご案内として、限定商品を購入し、割引券をご利用いただける特典をご用意しております。"
        second = "先着の方には送料無料でお届けしますので、今月のおすすめ商品もあわせてご購入ください。"
        pairs = [
            {"a": {"row": 1, "host": "store.test"}, "b": {"row": i, "host": f"peer{i}.test"},
             "witnesses": [[offset, 20, text, text.replace("商品", "書籍"), [["商品", "書籍"]]]]}
            for i, (offset, text) in enumerate(((20, first), (90, second), (90, second)), 2)
        ]
        self.assertIn((0, 200), pair_overlays(pairs, {1: 200})[1])
        self.assertNotIn((0, 200), pair_overlays(pairs[:2], {1: 200})[1])
        self.assertNotIn((0, 2400), pair_overlays(pairs, {1: 2400})[1])

    def test_sibling_title_pitches_need_distinct_versions(self):
        pitch = "電子書籍をレンタルして読むことが出来るサイトで有名で、{}無料サンプルも大量に揃っています。"
        pairs = [
            {"a": {"row": 1, "host": "store.test"}, "b": {"row": i, "host": "store.test"},
             "witnesses": [[5, 5, pitch.format("基本書"), pitch.format(title), [["基本書", title]]]]}
            for i, title in enumerate(("料理本", "入門書", "登山記録"), 2)
        ]
        self.assertIn((0, 200), pair_overlays(pairs, {1: 200})[1])
        self.assertFalse(pair_overlays(pairs[:2], {1: 200}))

    def test_repeated_slot_requires_five_sites_and_five_values(self):
        pitch = "今月限定の特典として、希望の{}が探したけど欲しい{}が見つからないという方にも、注文をおすすめしております。"
        pairs = [
            {"a": {"row": 1, "host": "store.test"}, "b": {"row": i, "host": f"peer{i}.test"},
             "witnesses": [[5, 5, pitch.format("基本書", "基本書"), pitch.format(title, title),
                            [["基本書", title], ["基本書", title]]]]}
            for i, title in enumerate(("料理本", "入門書", "登山記録", "旅行案内", "事典新版"), 2)
        ]
        self.assertIn((0, 240), pair_overlays(pairs, {1: 240})[1])
        self.assertNotIn((0, 240), pair_overlays(pairs[:4], {1: 240})[1])

    def test_duplicate_testimonials_require_distinct_attributions(self):
        quote = "このトレーニングは、誰でもできる簡単なものですが、毎日の生活の中で無理をせずに続けることが大事だと感じました。"
        first = "（山田花子様）" + quote
        second = "（田中太郎様）" + quote
        self.assertEqual(document_reason(first + "\n" + second), "identical_testimonial_with_distinct_names")
        self.assertIsNone(document_reason(first + "\n" + first))

    def test_reference_saturated_bucket_still_compares_fresh_targets(self):
        tail = "で設備点検を依頼する際に必要な手続きと料金について、実際の作業手順や申し込みの前に確認しておきたい条件まで詳しく解説しています。"

        def page(row, prefix):
            return {"row": row, "host": f"{row}.test", "path": "/", "spans": [(0, prefix + tail)]}

        reference = [page(i, "東京都小金井市") for i in range(30)]
        target = page(30, "神奈川県川崎市")
        matches = source_pairs([*reference, target], broad=True, target_rows={30})
        self.assertTrue(matches)
        self.assertTrue(all(r["b"]["row"] == 30 for r in matches))

    def test_exact_bound_for_all_successes(self):
        self.assertAlmostEqual(lower_bound(20, 20), .05 ** (1 / 20), places=12)
        self.assertAlmostEqual(lower_bound(1500, 1500), .05 ** (1 / 1500), places=12)
        self.assertEqual(lower_bound(0, 100), 0)


if __name__ == "__main__":
    unittest.main()
