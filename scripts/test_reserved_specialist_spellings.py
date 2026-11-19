import unittest
from collections import Counter
from unittest.mock import Mock, patch

import reserved_specialist_spellings as reserved
import selection_manifest as manifest


class ReservedSpecialistTest(unittest.TestCase):
    def test_only_the_independently_accepted_occurrences_are_bound(self):
        exact = {term:{key} for term,key in reserved.ACCEPTED.items()}
        proof = reserved.reviewed_positives(exact)
        self.assertEqual(proof['confirmed_sentence_id_sha256'], reserved.ACCEPTED)
        exact[reserved.NARROW[0]].add('a'*64)
        with self.assertRaises(ValueError):
            reserved.reviewed_positives(exact)

    def test_q4_q5_replay_uses_whole_original_parent_rows(self):
        replay = reserved.ProductionReplay.__new__(reserved.ProductionReplay)
        replay.campaign_model = "fixture"
        replay.counts = Counter()
        replay.precision = Mock()
        a, b = (manifest.Entry.from_text(3, i, i+1, "あい") for i in range(2))
        record = {"text":"あい", "url":""}
        replay.precision.choose.return_value = [b]
        with patch.object(reserved.refine_selection, "choose", return_value=[a,b]) as chooser:
            replay.check(record, [a,b], [a,b], [b])
            chooser.assert_called_once_with(record, [a,b], qualify=True, model_directory="fixture", final_checks=True)
            replay.precision.choose.assert_called_once_with(record, [a,b])
        self.assertEqual(replay.counts["polished_replayed_source_rows"], 1)
        self.assertEqual(replay.counts["precision_ordered_page_mismatches"], 0)
        replay.precision.choose.return_value = []
        with patch.object(reserved.refine_selection, "choose", return_value=[b]):
            replay.check(record, [a,b], [a,b], [b])
        self.assertEqual(replay.counts["precision_whole_page_rejected"], 1)
        self.assertEqual(replay.counts["polished_saved_centers_missing_on_replay"], 1)
        self.assertEqual(replay.counts["precision_saved_centers_missing_on_replay"], 1)


if __name__ == '__main__':
    unittest.main()
