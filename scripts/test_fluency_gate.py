import hashlib
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

try:
    import numpy as np
    import fluency_gate as gate
except ModuleNotFoundError as error:
    if error.name != "numpy":
        raise
    raise unittest.SkipTest("optional causal language model requires NumPy") from error


class FluencyGateTest(unittest.TestCase):
    def test_calibration_and_exact_lexical_gate(self):
        raw = Path(gate.__file__).with_name("fluency_calibration.json").read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(), gate.CALIBRATION_SHA)
        shared = "専門用語を専門用語だけで説明すると分かりにくい。"
        self.assertTrue(gate.cheap_candidate(shared * 4))
        self.assertFalse(gate.cheap_candidate("今日は晴れました。"))
        lines = [(0, shared), (2, shared), (4, shared)]
        with patch.object(gate, "passages", return_value=lines):
            self.assertFalse(gate.cheap_candidate("合成文書"))

    def test_predictions_preserve_full_quantized_model_input(self):
        model = SimpleNamespace(tokenizer=None)
        with (
            patch.object(gate, "context_pairs", return_value=[1, 2]),
            patch.object(gate, "score_pairs", return_value=0.0373) as scored,
        ):
            value = gate.Gate(model).score([])
            self.assertTrue(gate.decision(value))
            scored.assert_called_once_with(model, [1, 2], False)

    def test_selected_loss_positions_equal_original_model_loss(self):
        ids = [[1, 2, 4, 3, 0], [1, 4, 2], [1, 3, 4, 1, 2]]

        class FakeSession:
            def run(self, _, inputs):
                shape = inputs["input_ids"].shape + (5,)
                return [np.arange(np.prod(shape), dtype=np.float32).reshape(shape) * 0.02]

        model = gate.LanguageModel.__new__(gate.LanguageModel)
        model.pad = 0
        model.session = FakeSession()
        full = model.losses(ids)
        local = model.losses_at(ids, [1, 0, 2], [2, 2, 1])
        for before, after, start, width in zip(full, local, [1, 0, 2], [2, 2, 1]):
            np.testing.assert_array_equal(before[start : start + width], after)


if __name__ == "__main__":
    unittest.main()
