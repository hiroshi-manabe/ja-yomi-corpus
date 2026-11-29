from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from yomi_rendaku_review import candidate_pairs, confirm_compounds, initial_alternatives, run, voicing_decision


def draft(number, left, target, reading):
    return {"number": number, "text": left + target, "units": [
        *([{"surface": left, "span": (0, len(left))}] if left else []),
        {"surface": target, "span": (len(left), len(left) + len(target)), "number": "1", "reading": reading},
    ]}


class RendakuReviewTest(unittest.TestCase):
    def test_only_initial_voicing_changes_are_candidates(self):
        self.assertEqual(initial_alternatives("ハコ", ["バコ", "パコ", "ハコ", "バコウ", "ザコ"]), ["バコ", "パコ"])
        self.assertEqual(initial_alternatives("ブソク", ["フソク"]), ["フソク"])

    def test_sentence_start_and_punctuation_do_not_form_a_pair(self):
        rows = [draft(1, "", "不足", "フソク"), draft(2, "、", "不足", "ブソク"),
                draft(3, "人手", "不足", "フソク")]
        pair, = candidate_pairs(rows, lambda _: ["ブソク", "フソク"])
        self.assertEqual(pair["id"], "3.1")
        self.assertEqual(pair["marked"], "⟦人手｜不足⟧")

    def test_a_change_beyond_initial_voicing_is_pending_escalation(self):
        self.assertEqual(voicing_decision("ショウチュウ", {"reading": "ジョウチュウ"}),
                         {"status": "initial_voicing_variant", "initial_voicing": "voiced",
                          "accepted_reading": "ジョウチュウ"})
        self.assertEqual(voicing_decision("フソク", {"reading": "フソク"}),
                         {"status": "same_reading", "initial_voicing": "unvoiced",
                          "accepted_reading": "フソク"})
        self.assertEqual(voicing_decision("フソク", {"reading": "ブソウ"}),
                         {"status": "escalation_pending", "reason": "reading_differs_beyond_initial_voicing"})
        self.assertEqual(voicing_decision("フソク", {"reading": None}), {"status": "unresolved"})

    @patch("yomi_rendaku_review.APIQueryCache")
    @patch("yomi_rendaku_review.ask")
    def test_only_compound_labels_are_forwarded(self, ask, _):
        rows = [draft(1, "人手", "不足", "フソク"), draft(2, "に", "箱", "ハコ")]
        ask.side_effect = [({"1.1": "COMPOUND", "2.1": "SEPARATE"}, []), ({"1.1": "ブソク?"}, [])]
        with TemporaryDirectory() as temp:
            first, second = run({"rows": rows}, compound_cache_path=Path(temp) / "compound.sqlite3")["pairs"]
        self.assertEqual([pair["id"] for pair in ask.call_args_list[1].args[0]], ["1.1"])
        self.assertEqual(first["draft"], "フソク")
        self.assertEqual(first["astra"]["reading"], "ブソク")
        self.assertEqual(first["astra"]["review"], ["uncertain_reading"])
        self.assertEqual(first["voicing"], {"status": "initial_voicing_variant", "initial_voicing": "voiced"})
        self.assertNotIn("astra", second)
        self.assertEqual((first["compound"], second["compound"]), ("COMPOUND", "SEPARATE"))

    @patch("yomi_rendaku_review.ask")
    def test_resolved_decisions_are_cached_and_uncertain_ones_are_retried(self, ask):
        rows = [draft(1, "人手", "不足", "フソク"), draft(2, "人手", "不足", "ブソク"),
                draft(3, "人手", "不足", "フソク")]
        pairs = candidate_pairs(rows, lambda _: ["フソク", "ブソク"])
        ask.side_effect = [({"1.1": "ブソク?"}, [dict(cached=True, ids=["1.1"])]),
                           ({"2.1": "ブソク"}, [dict(cached=False, ids=["2.1"])])]
        with TemporaryDirectory() as temp:
            path = Path(temp) / "compound.sqlite3"
            calls = confirm_compounds(pairs, object(), path)
            self.assertEqual(len(calls), 2)
            self.assertEqual([p["astra_source"] for p in pairs], ["request_cache", "fresh", "compound_cache"])
            self.assertNotIn("accepted_reading", pairs[0]["voicing"])
            self.assertEqual(pairs[2]["voicing"]["accepted_reading"], "ブソク")
            self.assertEqual(confirm_compounds(pairs, object(), path), [])
            self.assertEqual([p["astra_source"] for p in pairs], ["compound_cache"] * 3)
            self.assertEqual(ask.call_count, 2)
