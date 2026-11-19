import unittest
from unittest.mock import patch
from types import SimpleNamespace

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
        # Supply fixed source-stage fixtures. The production functions still decide the
        # per-occurrence boundary, locality, signed omission and batch identical-surface cap.
        test_docs = [{"id": str(i), "text": "「そうですよね。」"} for i in range(5)]
        n = len(test_docs[0]["text"])
        def sample(rows):
            return {}, [[1, 1, [[0, n]]] for _ in rows]
        def digest(obj):
            return select.OMISSION_HASH if "entries" in obj else select.PRECISION_HASH
        with (patch.object(select, "guarded", side_effect=sample),
              patch("refine_selection.recipe", return_value={}),
              patch("refine_selection.choose", side_effect=lambda r, e, **kw: e),
              patch("precision_policy.recipe", return_value={}),
              patch("precision_policy.fingerprint", side_effect=digest),
              patch("precision_policy.load", return_value=SimpleNamespace(choose=lambda r,e: e))):
            chosen, counts = select.select_documents(test_docs, ".")
            back, _ = select.select_documents(list(reversed(test_docs)), ".")
        self.assertEqual(len(chosen), 3)
        self.assertEqual([s["id"] for s in chosen], list(reversed([s["id"] for s in back])))
        self.assertTrue(all(s["start"] == 0 and s["end"] == n and s["text"] == test_docs[0]["text"] for s in chosen))
        self.assertEqual(counts["omitted_by_stage"]["identical_surface_cap"], 2)
        self.assertEqual(counts["fragments"], sum(counts["omitted_by_stage"].values()) + counts["selected"])

    def test_empty_batch_has_no_model_or_source_dependency(self):
        selected, counts = select.select_documents([], ".")
        self.assertEqual(selected, [])
        self.assertEqual(counts["selected"], 0)


if __name__ == "__main__":
    unittest.main()
