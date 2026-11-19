import unittest
from unittest.mock import patch
from types import SimpleNamespace
import quality_policy

import select_documents as select


class LocalSelectionTest(unittest.TestCase):
    def test_document_id_stability_and_source_identity(self):
        local = {"id": "alpha", "text": ""}
        source = {"id": "beta", "fineweb2_row": 0, "text": "", "url": "https://example.org"}
        rows = select.checked_documents([local, source])
        self.assertEqual(rows, list(reversed(select.checked_documents([source, local]))))
        self.assertGreaterEqual(rows[0][0], 1 << 63)
        self.assertEqual(rows[1][0], 0)
        for docs in ([local, local], [source, dict(source, id="other")],
                     [dict(source, fineweb2_row=True)], [dict(source, fineweb2_row=-1)],
                     [dict(local, text=3)]):
            with self.assertRaises(ValueError):
                select.checked_documents(docs)

    def test_existing_context_rank_and_counts_on_duplicate_sources(self):
        dialogue = "先生が笑って答えました。\n「そうですよね。」\n僕も笑って答えました。"
        test_docs = [{"id": str(i), "text": dialogue} for i in range(5)]
        selector = quality_policy.QualitySelector(SimpleNamespace(matches=lambda *args: False),
                                                 SimpleNamespace(flags=lambda *args: False))
        with patch("quality_policy.load_quality_selector", return_value=selector):
            chosen, counts = select.select_documents(test_docs, ".")
            back, _ = select.select_documents(list(reversed(test_docs)), ".")
        self.assertEqual(len(chosen), 3)
        self.assertEqual([s["id"] for s in chosen], list(reversed([s["id"] for s in back])))
        self.assertTrue(all(dialogue[s["start"]:s["end"]] == s["text"] == "「そうですよね。」" for s in chosen))
        self.assertEqual(counts["omitted_by_stage"]["identical_surface_cap"], 2)
        self.assertEqual(counts["fragments"], sum(counts["omitted_by_stage"].values()) + counts["selected"])

    def test_empty_batch_has_no_model_or_source_dependency(self):
        selected, counts = select.select_documents([], ".")
        self.assertEqual(selected, [])
        self.assertEqual(counts["selected"], 0)


if __name__ == "__main__":
    unittest.main()
