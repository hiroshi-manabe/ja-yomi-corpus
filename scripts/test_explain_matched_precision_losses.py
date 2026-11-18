import unittest
from unittest.mock import Mock

from explain_matched_precision_losses import Attribution, UNION
import selection_manifest as manifest


def fixture(surfaces):
    text = ''.join(surfaces)
    entries = []
    start = 0
    for surface in surfaces:
        end = start + len(surface)
        entries.append(manifest.Entry.from_text(1, start, end, text))
        start = end
    return {"text": text, "url": "https://example.test/"}, entries


class MatchedLossesTest(unittest.TestCase):
    def test_replay_uses_entire_affected_page_and_separates_fluency_from_other_dispositions(self):
        record, entries = fixture(["関数と小説。", "行政と予算案。", "無印。", "小説。"])
        real, no_gate = Mock(), Mock()
        real.privacy_hold.return_value = False
        real.choose.return_value = entries[2:]
        no_gate.choose.return_value = [entries[0], *entries[2:]]
        study = Attribution(real, no_gate)
        study.observe(record, entries, entries[2:])
        real.choose.assert_called_once_with(record, entries)
        no_gate.choose.assert_called_once_with(record, entries)
        self.assertEqual(study.replayed_spans, 4)
        for probe in ("technical", "fiction"):
            self.assertEqual(study.support[probe]["restored_without_fluency"].report(),
                             {"occurrences": 1, "documents": 1, "coarse_sites": 1})
        self.assertEqual(study.support["public_affairs"]["still_lost_without_fluency"].occurrences, 1)
        self.assertEqual(study.support["fiction"]["counterfactual_precision"].occurrences, 2)
        self.assertEqual(study.support[UNION]["lost"].report(), {"occurrences": 2, "documents": 1, "coarse_sites": 1})

    def test_unaffected_unmarked_and_held_pages_do_not_request_model_decisions(self):
        real, no_gate = Mock(), Mock()
        real.privacy_hold.return_value = False
        study = Attribution(real, no_gate)
        record, entries = fixture(["関数。", "無印。"])
        study.observe(record, entries, entries[:1])
        record, entries = fixture(["無印。"])
        study.observe(record, entries, [])
        real.privacy_hold.return_value = True
        probe = Mock()
        study.observe(record, [probe], [])
        probe.recover.assert_not_called()
        real.choose.assert_not_called()
        no_gate.choose.assert_not_called()
        self.assertEqual((study.held, study.input_docs), (1, 2))

    def test_disagreement_with_saved_ordered_decisions_is_fatal(self):
        record, entries = fixture(["関数。", "無印。"])
        real, no_gate = Mock(), Mock()
        real.privacy_hold.return_value = False
        real.choose.return_value = []
        no_gate.choose.return_value = []
        with self.assertRaisesRegex(ValueError, "ordered stored"):
            Attribution(real, no_gate).observe(record, entries, entries[1:])


if __name__ == "__main__":
    unittest.main()
