import random
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import review_manifest_sample as audit
import selection_manifest as manifest
import source_snapshot as source


class TestManifestDraw(unittest.TestCase):
    def test_draw_matches_uniform_ranks_over_actual_entries_across_shards(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            policy = manifest.initialize(root, {'version':'test'})
            shards = [source.Shard(i, 2*i, 'unused', 1, 2, 2, 0, str(i)*64) for i in range(2)]
            full = []
            for shard in shards:
                with manifest.ShardManifest(root, shard, policy) as m:
                    m.mark_outside_frame([source.Group(0, shard.first_row, 1)])
                    row = shard.first_row + 1
                    entries = [manifest.Entry.from_text(row, i, i+1, '春夏秋冬') for i in range(1+3*shard.number)]
                    m.write_group(source.Group(1, row, 1), entries, visited_rows=1)
                    full.extend(entries)
            with patch.object(source, 'shards', return_value=shards):
                state, selected = audit.draw(root, 3, 12)
            self.assertEqual(state['sentences'], len(full))
            self.assertEqual(selected, [full[i] for i in sorted(random.Random(12).sample(range(len(full)), 3))])


if __name__ == '__main__':
    unittest.main()
