"""Regression cases for selecting Japanese prose from consecutive source sentences."""

import unittest

from locality_templates import geographic_page_reasons, has_place_mention, place_template_reasons, repeated_place_keys
from prose_passages import final_membership, passage_membership
from thinning_pilot import web_documents


class PassageTests(unittest.TestCase):
    def test_local_run_keeps_one_neighbor_and_stops_at_blank(self):
        text = "本気？最初の文です。\r\n次の文です。そうなの！本当？\r\n　\r\n別の段落です。"
        m = passage_membership(text, "")
        self.assertEqual(m.local_runs, {1, 2})
        self.assertEqual(m.anchored, {0, 1, 2, 3})
        self.assertEqual(m.document_gate, set(range(6)))

    def test_removed_content_does_not_create_neighbors(self):
        for separator in ("\n-\n", "\n\n", "\r\n　\r\n", "間が空いた？", "…。"):
            with self.subTest(separator=separator):
                self.assertFalse(passage_membership("最初です。" + separator + "次です。", "").anchored)
        self.assertEqual(passage_membership("「最初の文。」「次の文。」", "").local_runs, {0, 1})

    def test_incomplete_fragments_cannot_anchor(self):
        m = passage_membership("第一文です。しております。良いですか？", "")
        self.assertEqual(m.document_gate, {0, 1, 2})
        self.assertFalse(m.anchored)
        self.assertFalse(passage_membership("発売日です。作品は「例の映画!!」を紹介しました。", "").anchored)

    def test_geographic_suspicion_and_verified_repetition(self):
        self.assertTrue(has_place_mention("旅行で西東京市を訪れました。"))
        self.assertFalse(place_template_reasons("旅行で西東京市を訪れました。"))
        self.assertTrue(place_template_reasons("彦根市にあって会社設立が得意な税理士事務所を表示しています。"))
        obs = [("今月のイベントは" + place + "で開催される予定です。", "https://example.org/" + str(i))
               for i, place in enumerate(("羽村市", "あきる野市", "西東京市"))]
        catalog = repeated_place_keys(obs)
        self.assertTrue(catalog)
        self.assertTrue(place_template_reasons(*obs[0], repeated=catalog))
        self.assertFalse(place_template_reasons(obs[0][0], "https://other.example/page", repeated=catalog))

    def test_places_only_reject_a_page_with_list_evidence(self):
        lines = ["北海道 東京都 京都府 大阪府", "奈良県 滋賀県 静岡県 岩手県", "富山県 秋田県 青森県 兵庫県"]
        text = "\n".join(lines + ["きちんと読めます。次の文もあります。"])
        self.assertEqual(geographic_page_reasons(text), ("geographic_keyword_page",))
        self.assertFalse(final_membership(text, "").anchored)
        self.assertTrue(passage_membership(text, "").local_runs)
        report = "\n".join(line + " の各地を取材しました。" for line in lines)
        self.assertFalse(geographic_page_reasons(report))

    def test_lexical_pipeline_uses_final_membership(self):
        row = {"text": "見出し\n旅は初めてです。旅行で彦根市を訪れました。楽しかったですか？", "url": "https://example.org/"}
        m = final_membership(row["text"], row["url"])
        self.assertEqual(m.anchored, {1, 2, 3})
        self.assertEqual(len(web_documents([(31, row)], [31], prose_passages=True)[0]), len(m.anchored))


if __name__ == "__main__":
    unittest.main()
