"""Regression cases for the boundaries reported during the FineWeb2 review."""

import unittest

import strict_selection as strict
from locality_templates import repeated_locality_keys
from thinning_pilot import web_documents


class StrictSelectionTests(unittest.TestCase):
    def test_truncation_and_sentence_endings(self):
        for text in ("続きは…", "続きは...」", "続きは…。」", "それで。。。"):
            self.assertIn("terminal_ellipsis", strict.strict_reasons(text))
        self.assertEqual(strict.strict_reasons("少し…いや、ずいぶん驚いた。"), ())
        self.assertIn("trailing_comma", strict.strict_reasons("長い話の途中で改行が入り、その先の文章が別の行に続いているので、」"))
        self.assertEqual(strict.strict_reasons("「元気ですか？」"), ())
        self.assertEqual(strict.strict_reasons("(勿論です。)"), ())
        self.assertEqual(strict.strict_reasons("「漢字！」"), ())
        self.assertIn("short_without_stop", strict.strict_reasons("あ" * 24))
        self.assertEqual(strict.strict_reasons("あ" * 25), ())

    def test_script_spacing_and_layout(self):
        for text in ("A/B 2026", "-", "ー。"):
            self.assertIn("no_japanese", strict.strict_reasons(text))
        for text in ("ﾊｲ!", "𠮟る。", "JR で行ける。"):
            self.assertEqual(strict.strict_reasons(text), ())
        self.assertIn("space_heavy", strict.strict_reasons("赤 青 緑 白 黒。"))
        self.assertIn("space_heavy", strict.strict_reasons("赤　　　青。"))
        self.assertNotIn("space_heavy", strict.strict_reasons("　 日本語 と USB。　 "))
        self.assertIn("comment_label", strict.strict_reasons("- 人気のコメント（１０）"))
        self.assertNotIn("comment_label", strict.strict_reasons("人気のコメントを読む。"))
        self.assertIn("pipe_table", strict.strict_reasons("｜項目｜仕様｜"))

    def test_distinct_municipalities_and_pages(self):
        host = "https://example.org/"
        places = ("羽村市", "あきる野市", "西東京市")
        headings = [p + "の見積もりを紹介します。" for p in places]
        aliases = [(h, host + "a/?id=" + str(i)) for i, h in enumerate(headings)]
        self.assertFalse(repeated_locality_keys(aliases))
        obs = [(h, host + str(i)) for i, h in enumerate(headings)]
        catalog = repeated_locality_keys(obs)
        self.assertIn("repeated_locality_template", strict.selection_reasons(*obs[0], repeated=catalog))
        self.assertNotIn("repeated_locality_template", strict.selection_reasons(headings[0], "https://other.org/a", repeated=catalog))
        self.assertFalse(repeated_locality_keys([(headings[0], url) for _, url in obs]))
        # Three pages and three places, but two places share their only page.
        self.assertFalse(repeated_locality_keys([(headings[0], host + c) for c in "abc"] +
                                                [(text, host + "a") for text in headings[1:]]))

    def test_public_eligibility_and_thinning_inputs_agree(self):
        row = {"text": "人気のコメント(10)\n読める文章です。\nA-Z\n続きは……", "url": "https://example.org/"}
        records = [(11, row)]
        summary = strict.profile(records, 24)
        self.assertEqual((summary["previously_eligible"], summary["eligible"]), (4, 1))
        self.assertEqual(len(web_documents(records, [11], strict_cleaning=True)[0]), summary["eligible"])
        self.assertEqual(len(web_documents(records, [11])[0]), 4)


if __name__ == "__main__":
    unittest.main()
