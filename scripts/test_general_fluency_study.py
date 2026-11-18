import unittest
from unittest.mock import patch

try:
    import general_fluency_study as study
except ModuleNotFoundError as error:
    if error.name != "numpy":
        raise
    raise unittest.SkipTest("optional fluency study requires NumPy") from error


class GeneralFluencyTest(unittest.TestCase):
    def test_word_gate_is_necessary_for_combined_policy(self):
        lines = list(
            enumerate(
                [
                    "専門用語で専門用語を説明します。",
                    "専門用語で装置を説明します。",
                    "専門用語を装置で確認します。",
                    "再び専門用語を説明します。",
                ]
            )
        )
        row = study.structured(lines)
        row.update(high=5, grammar=3, after_common=4, adjacency=0.2)
        calibration = {
            "scales": {k: (0.0, 1.0) for k in study.RISK_DIRECTIONS},
            "thresholds": {k: {"max": -0.5} for k in study.RULES},
        }
        with patch.object(study, "passages", return_value=lines):
            self.assertTrue(study.alert_mask(row, calibration)["adjacency_and_repeat"]["max"])
            self.assertTrue(study.prefilter("synthetic", calibration, "max"))
            calibration["thresholds"]["adjacency_and_repeat"]["max"] = 1.0
            self.assertFalse(study.alert_mask(row, calibration)["adjacency_and_repeat"]["max"])
            self.assertFalse(study.prefilter("synthetic", calibration, "max"))

    def test_gaps_and_hidden_fragments_cannot_form_context_pairs(self):
        lines = [(0, "第一文です。"), (2, "第二文です。"), (4, "第三文です。")]
        with patch.object(study, "passages", return_value=lines):
            self.assertIsNone(study.measure("synthetic", None))
            self.assertFalse(study.prefilter("synthetic", {}, "max"))


if __name__ == "__main__":
    unittest.main()
