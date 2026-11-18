import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import publisher_witness_retention as study
import selection_manifest as manifest
import source_snapshot as source


def key(entry):
    return hashlib.sha256(entry.sentence_id.encode("ascii")).hexdigest()


class WitnessRetentionTest(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.output = Path(work.name)
        shard = source.Shard(0, 0, "test", 100, 2, 1, 0, "0" * 64)
        mocked = patch.object(source, "shards", return_value=(shard,))
        mocked.start()
        self.addCleanup(mocked.stop)
        self.policy = manifest.initialize(self.output, {"method": "limit_identical_surfaces"})
        selected = manifest.Entry(0, 0, 10, b"a" * 16)
        other_copy = manifest.Entry(1, 0, 10, selected.digest)
        self.witnesses = [
            [key(selected), "site_a", "publisher_current"],
            [key(other_copy), "site_b", "reviewed_narration"],
        ]
        with manifest.ShardManifest(self.output, shard, self.policy) as db:
            db.write_group(source.Group(0, 0, 2), [selected], visited_rows=2)
        self.receipt = {"policy_sha256": self.policy, "complete_shards": 1, "sentences": 1}
        self.write_receipt()

    def write_receipt(self):
        (self.output / "assembly.json").write_text(json.dumps(self.receipt))

    def test_assembled_membership_is_occurrence_specific_and_offline(self):
        with (
            patch.object(study, "load_witnesses", return_value=(self.witnesses, "", "")),
            patch.object(source, "open_shard", side_effect=AssertionError("Source fetch attempted")),
        ):
            result = study.compare(self.output)
        counts = result["by_publisher_and_evidence"]
        self.assertEqual(counts["site_a"]["publisher_current"], {"verified": 1, "retained": 1})
        self.assertEqual(counts["site_b"]["reviewed_narration"], {"verified": 1, "retained": 0})
        self.assertEqual(result["fineweb2_selected_occurrences"], 1)
        self.assertEqual(result["stage"], "assembled")

    def test_refuses_incomplete_assembly_and_changed_inventory(self):
        self.receipt["complete_shards"] = 0
        self.write_receipt()
        with (
            patch.object(study, "load_witnesses", return_value=(self.witnesses, "", "")),
            self.assertRaisesRegex(ValueError, "complete assembled"),
        ):
            study.compare(self.output)
        data = manifest._inventory(self.output, self.policy, replay=False)
        data["shards"][0]["logical_sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "differ from the complete inventory"):
            study.find_observed(self.output, data, self.witnesses)

    def test_bound_public_evidence_is_unique_and_keeps_the_two_provenances(self):
        rows, _, _ = study.load_witnesses()
        self.assertEqual(len(rows), len({row[0] for row in rows}))
        self.assertTrue({"reviewed_narration", "publisher_current"} <= {row[2] for row in rows})


if __name__ == "__main__":
    unittest.main()
