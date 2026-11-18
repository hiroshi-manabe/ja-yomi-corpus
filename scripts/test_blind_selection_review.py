import contextlib
import io
from types import SimpleNamespace
import unittest

import audit_final_selection as audit
from blind_selection_review import ordered_positions, rate


class BlindReviewTest(unittest.TestCase):
    def setUp(self):
        self.chosen = {"retained": [(10, 0), (12, 0)], "quality_excluded": [(11, 0)]}
        self.contexts = {row: ([SimpleNamespace(start=0, end=2, text=text)], set())
                         for row, text in [(10, "甲。"), (11, "乙。"), (12, "丙。")]}
        self.contexts[11][1].add(0)
        self.state = ({"policy": "fixture"}, self.chosen, self.contexts)
        self.order = ordered_positions(self.chosen)

    def test_mixed_private_review_returns_verdicts_in_original_order(self):
        choices = {10: "u", 11: "p", 12: "b"}
        replies = iter(["wrong", " ".join(choices[row] for _, _, (row, _) in self.order)])
        display = io.StringIO()
        with contextlib.redirect_stdout(display):
            result = rate(self.state, audit.show, read=lambda _: next(replies), page_size=3)
        self.assertNotIn("乙。", display.getvalue())
        self.assertNotIn("retained", display.getvalue())
        self.assertEqual({"retained": ["usable", "boundary"], "quality_excluded": ["privacy"]}, result)
        report = audit.report(self.state, result)
        audit.verify_report(self.state, report)
        self.assertFalse(report["panels"]["retained"]["aggregate_only"])
        self.assertEqual([], report["panels"]["quality_excluded"]["receipts"])

    def test_cancel_writes_no_verdict_and_rejects_visible_rating_for_hidden_center(self):
        messages = []
        replies = iter(["u u u", "quit"])
        result = rate(self.state, lambda *args: None, read=lambda _: next(replies), write=messages.append)
        self.assertIsNone(result)
        self.assertIn("A withheld center requires the privacy verdict.", messages)

    def test_back_revises_preceding_page(self):
        for _, hidden in self.contexts.values():
            hidden.clear()
        replies = iter(["s", "back", "b", "again", "u", "u"])
        result = rate(self.state, lambda *args: None, read=lambda _: next(replies), write=lambda _: None, page_size=1)
        pool, rank, _ = self.order[0]
        self.assertEqual("boundary", result[pool][rank])
        self.assertCountEqual(["usable", "usable", "boundary"], sum(result.values(), []))


if __name__ == "__main__":
    unittest.main()
