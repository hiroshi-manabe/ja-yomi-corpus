import bisect
import hashlib
import json
import random
import unittest
from pathlib import Path

import audit_final_selection as audit
import audit_source_qualification as qualification
import compare_selection
import selection_manifest as manifest
import source_snapshot as source
import supplement_review_frames as review


class SupplementReviewFrameTest(unittest.TestCase):
    def test_historical_geometry_and_commitment(self):
        docs = Path(__file__).resolve().parents[1] / "docs"
        old = json.loads((docs / "register-audit.json").read_bytes())["supplementary_search"]
        self.assertEqual(
            old["ordered_blocks"], random.Random(old["seed"]).sample(range(source.POPULATION // 500), 48)
        )
        ignore = set().union(*compare_selection.frames())
        registers = []
        for seed, width, count in review.REGISTER_FRAMES:
            blocks = random.Random(seed).sample(range(source.POPULATION // width), count)
            registers.append({i for n in blocks for i in range(n * width, (n + 1) * width)} - ignore)
        self.assertEqual([len(rows) for rows in registers], [24000, 79999])
        topics = set()
        for seed in qualification.DEVELOPMENT + qualification.INDEPENDENT:
            for block in random.Random(seed).sample(range((source.POPULATION + 31) // 32), 16):
                topics.update(range(block * 32, min(block * 32 + 32, source.POPULATION)))
        self.assertEqual(len(topics), 3072)
        historical = topics.union(*registers)
        actual = review.reserved_rows()
        self.assertIsInstance(actual, frozenset)
        self.assertEqual(actual, historical)
        self.assertEqual(len(actual), 107071)
        self.assertEqual(hashlib.sha256(manifest.canonical(sorted(actual))).hexdigest(), review.ROWS_SHA256)

    def test_intersections_with_frozen_production_geometry(self):
        settings = {"frame_recipe": {"seed": 2026111917, "stride": 64}}
        rows = sorted(review.reserved_rows())
        assessed_count = final_rejection_count = 0
        for shard in source.shards():
            self.assertEqual(shard.groups, (shard.rows + 999) // 1000)
            final_group, _ = audit.frame_group(shard, settings, final=True)
            for group in manifest.expected_frame(settings, shard):
                first = shard.first_row + group * 1000
                end = min(first + 1000, shard.first_row + shard.rows)
                count = bisect.bisect_left(rows, end) - bisect.bisect_left(rows, first)
                assessed_count += count
                if group == final_group:
                    final_rejection_count += count
        self.assertEqual(assessed_count, 1064)
        self.assertEqual(final_rejection_count, 0)


if __name__ == "__main__":
    unittest.main()
