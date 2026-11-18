import random
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import audit_final_selection as audit
import selection_manifest as manifest
import source_snapshot as source


class FreshRetainedFrameTest(unittest.TestCase):
    def setUp(self):
        self.directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.catalog = [source.Shard(n, n * 100, f'{n}.parquet', 100, 100, 5, 8, str(n) * 64)
                        for n in range(2)]
        self.enterContext(patch.object(source, 'shards', return_value=self.catalog))
        policy = manifest.initialize(self.directory, {'method': 'toy-fresh-draw'})
        self.entries = []
        for shard in self.catalog:
            with manifest.ShardManifest(self.directory, shard, policy) as stored:
                for number in range(shard.groups):
                    group = source.Group(number, shard.first_row + number * 20, 20)
                    found = []
                    # Empty groups and zero-, one- and two-occurrence pages across both shards.
                    if number != 2:
                        for row in range(group.first_row, group.first_row + group.rows):
                            for part in range(row % 3):
                                found.append(manifest.Entry.from_text(row, part, part + 1, 'あい'))
                    stored.write_group(group, found, visited_rows=group.rows)
                    self.entries.extend(found)

    def test_dense_exclusions_target_exact_ranks_across_groups_and_shards(self):
        remaining = {2, 25, 109, 182}
        excluded = set(range(205)) - remaining
        eligible = [e for e in self.entries if e.row in remaining]
        self.assertGreater(len(eligible), len(remaining))
        self.assertLess(len(eligible), len(self.entries) * 0.05)
        for seed in (0, 1, 27, 806):
            inventory, observed, counts = audit.fresh_retained_frame(self.directory, 4, seed, excluded)
            ranks = sorted(random.Random(seed).sample(range(len(eligible)), 4))
            expected = [eligible[i] for i in ranks]
            random.Random(seed + 1).shuffle(expected)
            self.assertEqual(observed, expected)
            self.assertEqual(counts, {
                'total_occurrences': len(self.entries), 'eligible_after_prior_review': len(eligible),
                'excluded_by_prior_review': len(self.entries) - len(eligible), 'drawn': 4, 'draw_seed': seed,
            })
            self.assertEqual(inventory['sentences'], len(self.entries))

    def test_zero_requested_empty_and_short_pools(self):
        excluded = set(range(200))
        _, observed, counts = audit.fresh_retained_frame(self.directory, 120, 11, excluded)
        self.assertEqual(observed, [])
        self.assertEqual(counts['eligible_after_prior_review'], 0)
        self.assertEqual(counts['excluded_by_prior_review'], len(self.entries))
        excluded.remove(2)
        _, observed, counts = audit.fresh_retained_frame(self.directory, 120, 11, excluded)
        self.assertEqual(set(observed), {e for e in self.entries if e.row == 2})
        self.assertEqual((counts['drawn'], counts['eligible_after_prior_review']), (2, 2))
        _, observed, counts = audit.fresh_retained_frame(self.directory, 0, 11, excluded)
        self.assertEqual((observed, counts['eligible_after_prior_review']), ([], 2))

    def test_unrestricted_helper_preserves_its_exact_historical_order(self):
        inventory, observed = audit.retained_frame(self.directory, 13, 97)
        positions = sorted(random.Random(97).sample(range(len(self.entries)), 13))
        expected = [self.entries[i] for i in positions]
        random.Random(98).shuffle(expected)
        self.assertEqual(observed, expected)
        self.assertEqual(inventory['sentences'], len(self.entries))


if __name__ == '__main__':
    unittest.main()
