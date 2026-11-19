import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import selection_manifest as manifest
import source_snapshot as source
from specialist_preassembly_proof import q4_competitors


class CompetitorBoundTest(unittest.TestCase):
    def test_counts_all_occurrences_even_on_same_page_and_rejects_changed_shard(self):
        directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        shards = [source.Shard(i, i * 2, f'{i}.parquet', 2, 2, 1, 8, str(i) * 64)
                  for i in range(2)]
        self.enterContext(patch.object(source, 'shards', return_value=shards))
        policy = manifest.initialize(directory, {'method': 'test-competitors'})
        for shard in shards:
            row = shard.first_row
            group = source.Group(0, row, 2)
            entries = [manifest.Entry.from_text(row, 0, 1, 'ああ')]
            if row == 0:
                entries.append(manifest.Entry.from_text(row, 1, 2, 'ああ'))
            entries.append(manifest.Entry.from_text(row + 1, 0, 1, 'い'))
            with manifest.ShardManifest(directory, shard, policy) as stored:
                stored.write_group(group, entries, visited_rows=2)

        inventory = manifest._inventory(directory, policy, False)
        target = manifest.text_digest('あ')
        missing = manifest.text_digest('う')
        expected = {target: {(0, 0, 1), (0, 1, 2), (2, 0, 1)}, missing: set()}
        self.assertEqual(q4_competitors(directory, inventory, [target, missing]), expected)
        inventory['shards'][1]['logical_sha256'] = '0' * 64
        with self.assertRaisesRegex(ValueError, 'Q4 payloads'):
            q4_competitors(directory, inventory, [target, missing])


if __name__ == '__main__':
    unittest.main()
