"""Distinguish nationwide prose from pages dominated by place-name lists."""

import unittest

from locality_templates import geographic_page_reasons, has_place_mention, place_template_reasons


REGIONS = (
    ("北海道", "青森県", "岩手県", "宮城県", "秋田県"),
    ("山形県", "福島県", "茨城県", "栃木県", "群馬県"),
    ("埼玉県", "千葉県", "東京都", "神奈川県", "新潟県"),
)


class GeographicPageTests(unittest.TestCase):
    def test_keyword_pages_with_three_dense_rows(self):
        lines = []
        for separator, regions in zip(("、", "／", "　｜　"), REGIONS):
            lines.extend(("今週のキーワード", separator.join(regions) + separator + "商品。"))
        text = "\n".join(lines)
        self.assertEqual(geographic_page_reasons(text), ("geographic_keyword_page",))
        self.assertEqual(geographic_page_reasons(lines[-1]), ())

    def test_normal_news_travel_and_sports(self):
        for story in (
            "の選手が走り、沿道の子どもたちが大きな拍手を送りました。",
            "の宿を訪ねた。道中で旅の話をゆっくり聞くことができた。",
            "における今年の状況については、取材班が現地を訪れて確認した。",
        ):
            text = "\n".join("、".join(places) + story for places in REGIONS)
            self.assertEqual(geographic_page_reasons(text), ())
        # A destination selector in the footer should not cost the body.
        footer = "\n".join(" / ".join(places) for places in REGIONS)
        body = "\n".join(["宿に着くと温かい食事が待っていました。翌朝は庭でのんびりと散歩を楽しみました。"] * 15)
        self.assertEqual(geographic_page_reasons(body + "\n" + footer), ())

    def test_geographic_service_copy_and_narrative(self):
        pitch = "埼玉県全域に鍵修理、交換、取付け、作成、鍵開けが対応可能です。"
        guide = "このページでは、本当に広島で選ぶべき結婚相談所を比較して紹介していきます。"
        empty = "静岡県-御殿場市での求人-ＩＴ情報がありませんでした。"
        link = "ここから埼玉県での鍵修理のエリア別料金一覧を確認することができます。"
        for text in (pitch, guide, empty, link):
            self.assertIn("place_commercial_copy", place_template_reasons(text))
        story = "所沢市で修理・交換してくれる鍵屋さんを探しました。"
        self.assertEqual(place_template_reasons("尼崎市で新築の住宅を購入しました。"), ())
        self.assertTrue(has_place_mention(story))
        self.assertEqual(place_template_reasons(story), ())
        self.assertEqual(place_template_reasons("このページでは広島でボランティアを続ける人の暮らしを紹介します。"), ())


if __name__ == "__main__":
    unittest.main()
