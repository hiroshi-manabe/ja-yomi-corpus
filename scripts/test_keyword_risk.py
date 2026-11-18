import unittest

from keyword_risk import assess
from passage_methods import evaluate_document


class KeywordRiskTests(unittest.TestCase):
    def test_short_and_sparse_pages_have_no_evidence(self):
        self.assertIsNone(assess(["今日の日記をここに書き残します。"]))
        self.assertIsNone(assess(["おはようございます。"] * 100))

    def test_embedded_interchangeable_query_slots_prompt_review(self):
        for noun in ("保険", "児童書"):
            rows = [f"今日の散歩中にたまたま{noun} {w}を見つけました。"
                    for _ in range(8) for w in ("価格", "通販", "評判")]
            evidence = assess(rows)
            self.assertEqual(evidence.sentences, 24)
            self.assertEqual(evidence.query_slots, 1)
            self.assertTrue(evidence.warrants_review())
            repeated = assess(rows[:1] * 24)
            self.assertEqual(repeated.query_slots, 0)
            self.assertFalse(repeated.warrants_review())

    def test_separate_candidate_policy_is_replayable(self):
        doc = "".join(f"明日も書店 旅{part}を確認します。"
                      for _ in range(8) for part in ("人", "館", "路"))
        _, masks = evaluate_document(doc)
        self.assertTrue(masks["bounded"])
        self.assertEqual(masks["hybrid"], masks["bounded"])
        self.assertFalse(masks["keyword_screened"])


if __name__ == "__main__":
    unittest.main()
