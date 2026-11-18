import bisect
import hashlib
import random
import unittest
from unittest.mock import patch

import audit_final_selection as audit
import collect_selection
import context_review_history as history
import directory_boilerplate_study
import search_fiction_chapters
import selection_manifest as manifest
import source_snapshot as source


class ContextReviewHistoryTest(unittest.TestCase):
    def test_reconstruct_early_draw_and_offline_commitment(self):
        with patch("socket.socket.connect", side_effect=AssertionError("Unexpected network")):
            early = history.early_candidate_rows()
            reserved = history.reserved_rows()
        self.assertEqual(len(early), 675)
        self.assertEqual(hashlib.sha256(manifest.canonical(sorted(early))).hexdigest(),
                         "fc0c084e0ad0078485faf9ff974dbb7971e9db34d89ed0c368c59fcc98e00238")
        self.assertTrue(early <= reserved)
        self.assertEqual(len(reserved), 51676)
        self.assertIsInstance(reserved, frozenset)

    def test_retained_geometry_and_final_rejection_group_capacity(self):
        settings = {"frame_recipe": {"seed": history.PRODUCTION_SEED, "stride": history.PRODUCTION_STRIDE}}
        rows = sorted(history.reserved_rows())
        directories = []
        chapters = []
        assessed_rows = 0
        for shard in source.shards():
            production = set(collect_selection.frame_groups(
                shard, history.PRODUCTION_SEED, history.PRODUCTION_STRIDE))
            chosen = random.Random(
                f"directories:{directory_boilerplate_study.SEED}:{source.REVISION}:{shard.number}"
            ).randrange(shard.groups)
            if chosen in production:
                directories.append((shard.number, chosen))
            chapters.extend((shard.number, g) for g in search_fiction_chapters.draw(shard) if g in production)
            final_group, _ = audit.frame_group(shard, settings, final=True)
            for group in production:
                first = shard.first_row + group * 1000
                end = min(first + 1000, shard.first_row + shard.rows)
                seen = bisect.bisect_left(rows, end) - bisect.bisect_left(rows, first)
                assessed_rows += seen
                if group == final_group:
                    self.assertEqual(seen, 0)
                    self.assertGreaterEqual(end - first - seen, audit.PER_SHARD)
        self.assertEqual(tuple(directories), history.DIRECTORY_GROUPS)
        self.assertEqual(tuple(chapters), history.CHAPTER_GROUPS)
        self.assertEqual(assessed_rows, 19894)


if __name__ == "__main__":
    unittest.main()
