import unittest
from unittest.mock import patch

from yomi_content_intake import PROMPT, VERDICTS, run


class ContentIntakeTests(unittest.TestCase):
    def test_screens_only_selected_cleared_text_and_applies_document_verdict(self):
        source = dict(rows=[
            dict(number=10, status="ready_for_reading", text="一文目です。"),
            dict(number=11, status="excluded"),
            dict(number=12, status="ready_for_reading", text="二文目です。"),
            dict(number=20, status="ready_for_reading", text="一般的な解説です。"),
        ])
        documents = dict(documents=[
            dict(url="https://example.invalid/one", text="選定範囲外の本文",
                 sentences=[dict(number=12, start=15), dict(number=11, start=10), dict(number=10, start=0)]),
            dict(url="https://example.invalid/two", text="二つ目の原文",
                 sentences=[dict(number=20, start=0)]),
        ])

        def assess(payload, ids, prompt, allowed, api_cache):
            self.assertEqual(ids, ["1", "2"])
            self.assertEqual(prompt, PROMPT)
            self.assertEqual(allowed, VERDICTS)
            self.assertEqual(payload, {"1": ["一文目です。", "二文目です。"], "2": ["一般的な解説です。"]})
            return {"1": "MINOR_SEXUAL", "2": "KEEP"}, dict(cached=False, usage={})

        with patch("yomi_content_intake.classify", side_effect=assess) as classify:
            cleared, safe, receipt = run(source, documents)
        classify.assert_called_once()
        self.assertEqual(cleared["rows"][:3], [dict(number=n, status="excluded") for n in (10, 11, 12)])
        self.assertEqual(cleared["rows"][3], source["rows"][3])
        self.assertIsNone(safe["documents"][0]["text"])
        self.assertIsNone(safe["documents"][0]["url"])
        self.assertEqual(safe["documents"][1], documents["documents"][1])
        self.assertEqual(receipt["excluded_documents"], 1)
        self.assertEqual(receipt["excluded_sentences"], 2)

    def test_no_call_when_no_document_has_cleared_rows(self):
        source = dict(rows=[dict(number=1, status="privacy_review")])
        documents = dict(documents=[dict(sentences=[dict(number=1, start=0)])])
        with patch("yomi_content_intake.classify") as classify:
            cleared, safe, receipt = run(source, documents)
        classify.assert_not_called()
        self.assertEqual(cleared, source)
        self.assertEqual(safe, documents)
        self.assertEqual(receipt["screened_documents"], 0)


if __name__ == "__main__":
    unittest.main()
