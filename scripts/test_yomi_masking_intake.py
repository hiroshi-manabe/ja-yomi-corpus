import unittest
from unittest.mock import patch

from yomi_masking_intake import apply_skips, screen


class MaskingIntakeTest(unittest.TestCase):
    @patch("yomi_masking_intake.judge_unit")
    def test_only_corrected_mixed_units_are_checked_and_masked_sentences_keep_text(self, judge):
        def unit(surface, method="api", start=0):
            return {"surface": surface, "method": method, "span": (start, start + len(surface))}

        def sentence(number, *units, status="draft"):
            return dict(number=number, status=status, units=units, text="".join(item["surface"] for item in units))

        rows = [
            sentence(1, unit("山○")),
            sentence(2, unit("田"), unit("○", "no_reading_target", 1), unit("さん", "visible_kana", 2)),
            sentence(3, unit("Ｎ〇Ｋ")),
            sentence(4, unit("N〇K")),
            sentence(5, unit("二〇二四", "intentionally_unannotated_kanji_numeral")),
            sentence(6, unit("○_○", "kaomoji")),
            sentence(7, unit("3×4")),
            sentence(8, unit("○！", "no_reading_target")),
            sentence(9, unit("木●"), status="boundary_review"),
        ]
        judge.side_effect = lambda surface, cache: {"label": "KEEP" if surface == "3×4" else "MASKED"}
        report = screen(rows, cache=object())
        self.assertCountEqual([call.args[0] for call in judge.call_args_list], ["山○", "N〇K", "3×4"])
        self.assertEqual([(row["number"], row["skip"]) for row in report["rows"]],
                         [(1, True), (3, True), (4, True), (7, False)])
        apply_skips(rows, report)
        self.assertEqual(rows[2], dict(number=3, text="Ｎ〇Ｋ", status="skip_masking"))
        self.assertEqual(rows[1]["status"], "draft")
        self.assertEqual(rows[6]["status"], "draft")


if __name__ == "__main__":
    unittest.main()
