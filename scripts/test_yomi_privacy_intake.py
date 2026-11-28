import unittest
from unittest.mock import patch

from yomi_privacy_intake import FIRST, SECOND, run


class PrivacyIntakeTests(unittest.TestCase):
    def test_only_referrals_get_full_context_and_exclusion_scrubs_context(self):
        first = "山田太郎さんは逮捕された。"
        next_sentence = "同じ記事の一般的な説明です。"
        trailing = "この記事の末尾です。"
        full = first + next_sentence + trailing
        rows = {"rows": [{"number": 1, "text": first}, {"number": 2, "text": next_sentence}]}
        documents = {"documents": [{"text": full, "url": "https://example.invalid",
                                    "sentences": [{"number": 1, "start": 0, "end": len(first)},
                                                  {"number": 2, "start": len(first),
                                                   "end": len(first + next_sentence)}]}]}

        def classify(data, ids, prompt, allowed, api_cache):
            self.assertEqual(ids, ["1"])
            if prompt == FIRST:
                self.assertEqual(data["1"]["sentence"], first)
                return {"1": "REVIEW"}, {}
            self.assertEqual(prompt, SECOND)
            self.assertEqual(data["document"], f"⟦1⟧{first}⟦/1⟧{next_sentence}{trailing}")
            self.assertNotIn("REVIEW", allowed)
            return {"1": "EXCLUDE"}, {}

        with patch("yomi_privacy_intake.classify", side_effect=classify) as called:
            cleared, safe_documents, receipt = run(rows, documents)
        self.assertEqual(called.call_count, 2)
        self.assertEqual(cleared["rows"][0], {"number": 1, "status": "excluded"})
        self.assertEqual(cleared["rows"][1]["status"], "ready_for_reading")
        self.assertIsNone(safe_documents["documents"][0]["text"])
        self.assertIsNone(safe_documents["documents"][0]["url"])
        self.assertEqual(receipt["excluded"], 1)
        self.assertNotIn(first, str(receipt))

    def test_incorrect_source_offsets_fail_before_requests(self):
        rows = {"rows": [{"number": 1, "text": "別の文です。"}]}
        documents = {"documents": [{"text": "置換前の文です。",
                                    "sentences": [{"number": 1, "start": 0, "end": 6}]}]}
        with patch("yomi_privacy_intake.classify") as called:
            with self.assertRaises(ValueError):
                run(rows, documents)
        called.assert_not_called()


if __name__ == "__main__":
    unittest.main()
