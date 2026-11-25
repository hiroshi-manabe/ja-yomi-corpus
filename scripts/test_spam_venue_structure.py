import unittest

from spam_publisher_blocklist import PublisherBlocklist
from spam_specialists import blocking_spans, specialist_overlays
from spam_venue_structure import mixed_venue_descriptions


class VenueDescriptionTests(unittest.TestCase):
    detail = "/spots/73104"
    blurbs = (
        "池のほとりにある小さな写真館です。家族の記念日に撮影をお願いできます。\n"
        "手すきの紙を一枚から販売する専門店です。染め方の相談にも乗ってくれます。\n"
        "宿場町から移築したガラス工房のギャラリーです。地元作家の作品が並びます。\n"
        "川沿いの築百年の建物を改修した居酒屋です。夜は船大工さんでにぎわいます。"
    )

    def test_distinct_venue_introductions_in_one_record(self):
        self.assertTrue(mixed_venue_descriptions(self.blurbs, self.detail))

    def test_curated_itinerary_and_labeled_facilities(self):
        self.assertFalse(mixed_venue_descriptions(self.blurbs, "/lists/73104"))
        self.assertFalse(mixed_venue_descriptions("関連スポット\n" + self.blurbs, self.detail))
        self.assertFalse(mixed_venue_descriptions("資料館の近くにあるプレース\n" + self.blurbs, self.detail))
        self.assertFalse(mixed_venue_descriptions("同じ敷地内にある複合施設です。\n" + self.blurbs, self.detail))

    def test_separately_authored_descriptions_of_same_named_business(self):
        same_venue = self.blurbs.replace("。", "。シオカゼテラスで楽しめます。")
        self.assertFalse(mixed_venue_descriptions(same_venue, self.detail))

    def test_flattened_cards_are_visible_to_review_and_pass_document_and_sentence_filters(self):
        record = {"url": "https://example.org" + self.detail, "text": self.blurbs}
        findings = specialist_overlays({1: record}, include_review=True)[1]
        self.assertIn("unlabelled-neighbouring-venue-cards", findings)
        self.assertEqual(blocking_spans(findings, len(self.blurbs)), {})
        self.assertNotIn(1, specialist_overlays({1: record}))

    def test_historical_nearby_place_and_story_labels_retain_no_blocking_authority(self):
        names = [
            "anonymous-business-blurbs-mixed-on-single-place-id",
            "anonymous-restaurant-blurbs-merged-under-one-place",
            "short-anonymous-restaurant-collage-on-place-detail",
            "single-place-entry-with-unlabelled-descriptions-of-unrelated-venues",
            "single-restaurant-record-made-of-unlabelled-multiple-venue-blurbs",
            "single-venue-record-assembled-from-unlabelled-shop-blurbs",
            "single-shop-with-unlabelled-venue-montage-including-play-facility",
            "single-venue-record-mixing-unlabelled-dining-and-retail-cards",
            "single-dining-venue-made-from-unlabelled-competing-restaurant-descriptions",
            "single-attraction-record-with-unlabelled-museum-and-park-blurbs",
            "attachment-page-filled-with-unlabelled-clipped-story-and-quote-fragments",
        ]
        self.assertEqual(blocking_spans({name: [(0, 110)] for name in names}, 110), {})
        blocklist = PublisherBlocklist()
        for url in ("http://placehub.co/places/68920", "https://plusme.info/post-668/attachment/670/",
                    "https://plusme.info/post-1252/attachment/1268/"):
            self.assertIsNone(blocklist.match(url))


if __name__ == "__main__":
    unittest.main()
