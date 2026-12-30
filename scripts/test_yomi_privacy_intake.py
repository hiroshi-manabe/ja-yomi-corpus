from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from yomi_api_cache import APIQueryCache
from yomi_privacy_intake import PROMPT, run


def fixture(specifications):
    rows, documents = [], []
    for prefix, sentences in specifications:
        text, items = prefix, []
        for sentence in sentences:
            number = len(rows) + 1
            start = len(text)
            text += sentence
            items.append(dict(number=number, start=start, end=len(text)))
            rows.append(dict(number=number, text=sentence))
        documents.append(dict(text=text, url="https://example.invalid", sentences=items))
    return dict(rows=rows), dict(documents=documents)


class PrivacyIntakeTests(unittest.TestCase):
    def test_three_wrong_ids_never_clear_the_document(self):
        source, documents = fixture([("警察", ["短い本文です。"])])
        invalid = dict(choices=[dict(finish_reason="stop", message=dict(content='{"wrong":"KEEP"}'))])
        with (TemporaryDirectory() as tmp,
              patch("yomi_privacy_intake.APIQueryCache", return_value=APIQueryCache(Path(tmp) / "test.sqlite3")),
              patch("yomi_api_cache.batch_transport", return_value=invalid) as transport):
            with self.assertRaisesRegex(ValueError, "privacy labels"):
                run(source, documents)
        self.assertEqual(transport.call_count, 3)

    def test_document_keyword_gate_and_exclusion_threshold_across_batches(self):
        source, documents = fixture([
            ("逮捕の報道です。", ["短い本文です。", "別の文です。"]),
            ("少年院についてです。", ["一つ目の文です。", "二つ目の文です。", "一般論です。"]),
            ("一般の記事です。", ["山田太郎さんの話です。"]),
        ])
        seen = set()

        def classify(data, ids, prompt, allowed, api_cache):
            seen.update(ids)
            self.assertEqual(prompt, PROMPT)
            self.assertEqual(allowed, ("KEEP", "EXCLUDE"))
            self.assertTrue(data["document"].startswith(("逮捕", "少年院")))
            self.assertIn(f"⟦{ids[0]}⟧", data["document"])
            return {key: "EXCLUDE" if key in {"1", "3", "4"} else "KEEP" for key in ids}, {}

        with (patch("yomi_privacy_intake.APIQueryCache"), patch("yomi_privacy_intake.BATCH_SIZE", 1),
              patch("yomi_privacy_intake.classify", side_effect=classify)):
            cleared, safe, receipt = run(source, documents)
        self.assertEqual(seen, {"1", "2", "3", "4", "5"})
        self.assertEqual([r["number"] for r in cleared["rows"] if r["status"] == "excluded"], [1, 3, 4, 5])
        for index in (0, 1):
            self.assertIsNone(safe["documents"][index]["text"])
            self.assertIsNone(safe["documents"][index]["url"])
        self.assertEqual(safe["documents"][2], documents["documents"][2])
        self.assertEqual(receipt["keyword_matched_documents"], 2)
        self.assertEqual(receipt["sentence_verdicts"], {"EXCLUDE": 3, "KEEP": 2})
        self.assertEqual(receipt["excluded"], 4)
        self.assertEqual(receipt["excluded_documents"], 1)
        self.assertNotIn("短い本文", str(receipt))

    def test_incorrect_source_offsets_fail_before_requests(self):
        source, documents = fixture([("逮捕の報道です。", ["元の文です。"])])
        source["rows"][0]["text"] = "別の文です。"
        with patch("yomi_privacy_intake.classify") as called:
            with self.assertRaises(ValueError):
                run(source, documents)
        called.assert_not_called()


if __name__ == "__main__":
    unittest.main()
