import unittest

from annotation_privacy import apply_judgment


class AnnotationPrivacyTest(unittest.TestCase):
    def setUp(self):
        text = "この記事では「容疑」と「有罪」の違いを説明します。"
        self.candidate = {"id": "example", "start": 8, "end": 8 + len(text), "text": text}

    def route(self, **fields):
        return apply_judgment({"candidate": self.candidate, **fields})

    def test_same_candidate_can_be_accepted_after_referral(self):
        pending = self.route()
        referral = self.route(model_judgment="review")
        accepted = self.route(model_judgment="review", human_judgment="keep")
        self.assertEqual([pending["status"], referral["status"], accepted["status"]],
                         ["awaiting_assessment", "needs_human_review", "ready_for_reading"])
        self.assertEqual(pending["candidate_key"], accepted["candidate_key"])
        self.assertEqual(referral["candidate_key"], accepted["candidate_key"])
        self.assertEqual(accepted["candidate"], self.candidate)
        self.assertEqual(accepted, self.route(model_judgment="keep"))

    def test_excluded_record_discards_all_content_and_human_can_override_model(self):
        excluded = self.route(model_judgment="keep", human_judgment="exclude",
                              context="private review context", readings=["private derived data"])
        self.assertEqual(set(excluded), {"candidate_key", "status"})
        self.assertEqual(excluded["status"], "excluded")
        self.assertEqual(excluded, self.route(model_judgment="exclude"))
        self.assertRegex(excluded["candidate_key"], r"^[a-f0-9]{64}$")
        self.assertEqual(self.route(model_judgment="exclude", human_judgment="keep")["candidate"],
                         self.candidate)

    def test_selected_occurrence_enters_annotation_without_an_implicit_judgment(self):
        from unittest.mock import Mock, patch
        from quality_policy import QualitySelector
        from select_documents import select_documents

        text = "先生が笑って答えました。\n「父が逮捕されたんですよね。」\n僕も笑って答えました。"
        selector = QualitySelector(Mock(**{"matches.return_value": False}),
                                   Mock(**{"flags.return_value": False}))
        with (patch("quality_policy.load_quality_selector", return_value=selector),
              patch("quality_policy.MINIMUM_SENTENCES_PER_DOCUMENT", 1)):
            candidates, counts = select_documents([{"id": "invented", "text": text}], ".")
        self.assertEqual(counts["selected"], 3)
        candidate = candidates[1]
        self.assertEqual(candidate["text"], "「父が逮捕されたんですよね。」")
        self.assertEqual(apply_judgment({"candidate": candidate})["status"], "awaiting_assessment")
        reviewed = apply_judgment({"candidate": candidate, "model_judgment": "review",
                                   "human_judgment": "exclude"})
        self.assertEqual(reviewed["status"], "excluded")
        self.assertNotIn("candidate", reviewed)

    def test_invalid_verdict_or_source_span_never_passes(self):
        with self.assertRaises(ValueError):
            self.route(model_judgment="unknown")
        with self.assertRaises(ValueError):
            self.route(candidate={**self.candidate, "end": 10})


if __name__ == "__main__":
    unittest.main()
