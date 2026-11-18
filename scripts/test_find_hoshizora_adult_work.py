import io
import unittest
import zipfile
from unittest.mock import patch

import find_hoshizora_adult_work as search


TITLE = "夕暮れの設計図"
BODY = (
    "仕事を終えた二人は、川べりに腰を下ろして、古い橋の明かりがともるまで静かに話し合った。"
    "来年の春には向こう岸まで歩いてみようと約束をして、それぞれの道をゆっくりと帰っていった。"
)
URL = "https://publisher.invalid/100"


def edition(tags, author_links="", body=BODY):
    outline = "".join(f"<li>{tag}</li>" for tag in tags)
    return (
        f'<h1>{TITLE}</h1><div class="workinfo-outline"><ul>{outline}</ul></div>'
        f'{author_links}<section id="chapter1"><p>{body}</p></section>'
    ).encode()


class VerifyWork(unittest.TestCase):
    def setUp(self):
        self.live = self.enterContext(patch.object(search, "fetch_live", return_value=None))
        self.historical = self.enterContext(
            patch.object(search.publisher, "historical", return_value=None)
        )
        self.nearby = self.enterContext(
            patch.object(search.publisher, "nearby_capture", return_value=None)
        )

    def verify(self, extra=""):
        record = {"text": "\n".join((TITLE, BODY, extra))}
        return search.verify_work([(URL, 1, record)], "17")

    def test_general_romance_between_adults_does_not_request_historical_lookup(self):
        self.live.return_value = edition(("小説", "恋愛", "全年齢対象"))
        flags, candidate = self.verify("主人公の二人は成人してから出会った。")
        self.assertIsNone(candidate)
        self.assertIn("best_rating_全年齢対象", flags)
        self.historical.assert_not_called()
        self.nearby.assert_not_called()

    def test_disjoint_rating_and_romance_evidence_does_not_verify_an_adult_novel(self):
        self.live.return_value = edition(("小説", "恋愛", "成人向け"), body="別作品の短い紹介。")
        self.historical.return_value = edition(("小説", "恋愛", "全年齢対象"))
        flags, candidate = self.verify()
        self.assertIsNone(candidate)
        self.assertIn("best_same_capture", flags)
        self.assertIn("best_rating_全年齢対象", flags)
        self.assertNotIn("adult_rated_body_matched_fiction", flags)
        self.nearby.assert_not_called()

    def test_historical_only_on_a_plausible_original_can_verify_fiction_without_a_romance_tag(self):
        self.nearby.return_value = ("invented-date", edition(("小説", "冒険", "成人向け")))
        flags, candidate = self.verify("本作は成人向けです。")
        self.assertIn("plausible_work_referred", flags)
        self.assertIn("adult_rated_body_matched_fiction", flags)
        self.assertEqual(candidate[2:], ("dated_nearby", False))
        self.historical.assert_called_once()
        self.nearby.assert_called_once()

    def test_epub_colophon_rating_binds_to_chapter_and_own_author_profile(self):
        packed = io.BytesIO()
        with zipfile.ZipFile(packed, "w") as archive:
            archive.writestr("mimetype", "application/epub+zip")
            archive.writestr(
                "OEBPS/content.opf",
                f'<package xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:title>{TITLE}</dc:title></package>',
            )
            archive.writestr("OEBPS/chapter1.xhtml", f"<html><body><p>{BODY}</p></body></html>")
            archive.writestr(
                "OEBPS/colophon.xhtml",
                '<html><nav>成人向け<a href="https://slib.net/a/17/">他の作</a></nav>'
                '<section class="author"><h2>著者</h2><a href="https://slib.net/a/28/">著者</a></section>'
                "<table><tr><th>作</th><td>著者</td></tr><tr><th>形式</th><td>小説</td></tr>"
                "<tr><th>レーティング</th><td>全年齢対象</td></tr></table></html>",
            )
        edition = search.colophon_edition(packed.getvalue())
        matched = search.publisher.match_work(edition, TITLE + BODY)
        self.assertIn("rating_全年齢対象", matched)
        self.assertIn("tag_小説", matched)
        self.assertNotIn("rating_成人向け", matched)
        self.assertNotIn(b"/a/17/", edition)
        self.assertIn(b"/a/28/", edition)
        self.assertEqual(search.publisher.match_work(edition, TITLE + "の感想です"), {"no_body_match"})

    def test_only_one_explicit_distinct_author_account_confirms_independence(self):
        original = '<a rel="author" href="/a/17/">元の著者</a>'
        other = '<a href="/a/28" rel="author">別の著者</a>'
        unrelated = '<a href="/a/28">紹介された著者</a>'
        for links, expected in [
            (other, True),
            (original, False),
            ("", False),
            (unrelated, False),
            (original + other, False),
        ]:
            with self.subTest(links=links):
                self.live.return_value = edition(("小説", "成人向け"), links)
                flags, candidate = self.verify()
                self.assertIsNotNone(candidate)
                self.assertIs(candidate[3], expected)
                self.assertEqual("distinct_author_account_from_external_control" in flags, expected)


if __name__ == "__main__":
    unittest.main()
