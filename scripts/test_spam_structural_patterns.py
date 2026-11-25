"""Check structural spam evidence against similar legitimate material."""

import unittest

from regional_rewrite import regional_copy_overlays, regional_rewrite_pairs
from spam_structural_patterns import (
    book_campaign_rows,
    book_offer,
    exact_locality_variation,
    inserted_heading_spans,
    numeric_placeholder_spans,
    regional_profile_intro_overlays,
    repeated_gambling_query_insertions,
    repeated_orphaned_prompt,
    stitched_search_snippets,
    structural_overlays,
)


class StructuralSpamTest(unittest.TestCase):
    def offer(self, title, price):
        return (
            f"電子書籍レンタルの{title}を無料で試し読みできます。{title}の発売情報です。詳しい手続きと試読の案内をご利用ください。携帯端末で楽しめる読みやすい形式でご用意しております。\n"
            f"|作品タイトル||{title}|\n"
            "|電子書籍ストアジャンル||物語|\n"
            f"|電子書籍ストア価格||{price}|\n"
            f"|{title}説明1||携帯端末対応|\n"
            f"|{title}執筆者等||著者|\n"
        )

    def test_offers_need_common_fields_and_multiple_sites(self):
        observations = [(i, site, book_offer(self.offer(title, price))) for i, site, title, price in (
            (1, "a.example", "第一作品", 480),
            (2, "b.example", "第二作品", 680),
            (3, "c.example", "第三作品", 480),
        )]
        self.assertTrue(all(offer for _, _, offer in observations))
        self.assertEqual(book_campaign_rows(observations), {1, 2, 3})
        self.assertFalse(book_campaign_rows(observations[:2]))
        self.assertFalse(book_campaign_rows([(i, "shop.example", offer) for i, _, offer in observations]))
        self.assertFalse(book_offer("この作品を電子書籍として無料で試し読みできます。"))

    def test_geographic_aliases_are_not_independent_places(self):
        pitch = "でお金を借りることを検討している場合は、取り扱い店舗を調べてからお申し込みください。"
        self.assertTrue(exact_locality_variation("宮崎県都城市" + pitch, "新潟県岩船郡粟島浦村" + pitch))
        self.assertFalse(exact_locality_variation("宮崎県都城市" + pitch, "都城市" + pitch))

    def test_heading_overlay_preserves_raw_offsets(self):
        heading = "特集：駅の向こうにある街"
        sentence = f"ト{heading}ップクラスの施設を目指します。"
        text = f"{heading}\n紹介します。{sentence}後の文章です。"
        spans = list(inserted_heading_spans(text))
        self.assertEqual([text[a:b] for a, b in spans], [sentence])
        self.assertFalse(list(inserted_heading_spans(f"{heading}\n記事の名は{heading}です。")))

    def test_numeric_placeholders_remove_only_the_affected_sentence(self):
        corrupt = "実験にＸＮＵＭＸ日かかりました。"
        text = "前の文は読めます。" + corrupt + "次の文も読めます。"
        self.assertEqual([text[a:b] for a, b in numeric_placeholder_spans(text)], [corrupt])
        self.assertFalse(list(numeric_placeholder_spans("XNUMXという変数を使います。変数の値は二日です。")))
        self.assertFalse(list(numeric_placeholder_spans("AXNUMX年の表記を説明します。")))

    def test_stitch_requires_multiple_lines_with_disordered_dates(self):
        def line(dates):
            return ("製品のサポートFAQについての情報です。だから更新した説明も読むとよいです。 " * 9
                    + " ".join(dates))
        chronological = line(("2020/9/1", "2020/10/1", "2021/01/01"))
        disordered = line(("2020/10/1", "2020/9/1", "2021/01/01"))
        self.assertFalse(stitched_search_snippets(chronological + "\n" + chronological))
        self.assertFalse(stitched_search_snippets(disordered + "\n" + chronological))
        self.assertTrue(stitched_search_snippets(disordered + "\n" + disordered))

    def test_search_snippets_require_mixed_result_metadata(self):
        text = ("[PDF]\n家族関係の呼称一覧\nRead: 123\n"
                "Jul 26, 2019 · 婚姻についての相談\nRead: 456\n"
                "Jun 22, 2017 · 掲示板の書き込み\n兄弟・姉妹 締切済 | 教えて！goo")
        self.assertTrue(stitched_search_snippets(text))
        self.assertFalse(stitched_search_snippets(text.replace("Read: 456", "閲覧数: 456")))
        self.assertFalse(stitched_search_snippets(text.replace("教えて！goo", "リンク集")))

    def test_repeated_english_query_insertions_require_gambling_and_variants(self):
        queries = ["winter bird survey"] * 6 + ["wild bird handbook", "tracking local birds"]
        prose = "".join(f"カジノの入金案内です。, {query}.\n" for query in queries)
        self.assertTrue(repeated_gambling_query_insertions(prose))
        self.assertFalse(repeated_gambling_query_insertions(prose.replace("カジノ", "公園")))
        self.assertFalse(repeated_gambling_query_insertions("カジノの案内です。, winter bird survey.\n" * 8))

    def test_repeated_malformed_query_needs_multiple_uses(self):
        broken = ["を消すにはが降りました。", "を消すにはの厚みがあります。",
                  "を消すにはで起きたことです。"]
        self.assertFalse(repeated_orphaned_prompt("".join(broken)))
        self.assertTrue(repeated_orphaned_prompt("".join(broken * 2)))
        self.assertFalse(repeated_orphaned_prompt("においを消すには毎日水を交換してください。" * 8))

    def test_regional_profile_reuse_marks_only_the_shared_intro(self):
        places = ("座間市", "小林市", "越生町")
        rows = {}
        for i, place in enumerate(places):
            intro = f"{place}から探しましょう！まずは無料登録してください。\n{place}から出会い系のプロフィール設定をして進めます。\n"
            tail = "".join(f"相手と連絡できたら私もうれしいと思います。候補番号{j}です。\n" for j in range(6))
            rows[i] = {"text": intro + tail, "url": f"https://example.test/bbs/area/{place}/"}
        result = regional_profile_intro_overlays(rows)
        self.assertEqual(set(result), set(rows))
        for row, (start, end) in result.items():
            self.assertTrue(rows[row]["text"][start:end].endswith("進めます。\n"))
        self.assertFalse(regional_profile_intro_overlays({i: rows[i] for i in (0, 1)}))

    def test_regional_rewrites_need_order_and_different_places(self):
        topics = ("空室対策", "共用階段", "エントランス", "受水槽", "駐車場", "防火設備",
                  "エレベーター", "外壁検査", "給湯室")
        shared = [
            f"{topic}に関する管理委託契約の料金を決める場合、現地で機器の状態を確認した上で、"
            f"{i + 6}人の担当者が今後の更新予定や改修費用を記録し" for i, topic in enumerate(topics)
        ]
        rows = {
            i: {"text": "".join(stem + end for stem in shared),
                "url": f"https://{site}.example/{region}/{place}/"}
            for i, site, region, place, end in (
                (1, "a", "東京都", "八王子市", "ます。"),
                (2, "b", "大阪府", "豊中市", "ておきます。"),
                (3, "c", "千葉県", "船橋市", "ていきます。"),
            )
        }
        self.assertEqual(len(list(regional_rewrite_pairs(rows))), 3)
        self.assertIn((0, len(rows[1]["text"])), regional_copy_overlays(rows)[1])
        self.assertNotIn((0, len(rows[1]["text"])), regional_copy_overlays({i: rows[i] for i in (1, 2)})[1])
        other = dict(rows[2], url=rows[1]["url"])
        self.assertFalse(list(regional_rewrite_pairs({1: rows[1], 2: other})))

    def test_paired_review_spans_need_the_original_offsets(self):
        left = ["このクリニック横浜院の口コミを確認しました。",
                "こちらではクリニック横浜院の良い評判を詳しく解説します。",
                "初めての方へクリニック横浜院の悪い評判も調べました。"]
        right = [sentence.replace("横浜", "神戸") for sentence in left]
        offsets = [0, len(left[0]), len(left[0] + left[1])]
        match = {"a": {"row": 1}, "b": {"row": 2}, "witnesses": [
            [i, i, a, b, [["横浜", "神戸"]]] for i, a, b in zip(offsets, left, right, strict=True)
        ]}
        records = {1: {"text": "".join(left), "url": "http://example.test/a"},
                   2: {"text": "余分な接頭辞" + "".join(right), "url": "http://example.test/b"}}
        found = structural_overlays(records, [match])
        self.assertEqual(len(found[1]["clinic_branch_in_repeated_review_copy"]), 3)
        self.assertNotIn(2, found)


if __name__ == "__main__":
    unittest.main()
