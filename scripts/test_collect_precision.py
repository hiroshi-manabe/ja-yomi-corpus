import contextlib
import io
import json
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import archive_release
import collect_precision as collect
import collect_selection
import precision_policy
import selection_manifest as manifest
import source_snapshot as source


class PrecisionCollectorTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.base, self.out = self.root / 'q4', self.root / 'q5'
        self.shards = [source.Shard(i, i*12, f'{i}.parquet', 1000, 12, 4, 8, f'{i:064x}') for i in range(2)]
        self.ancestor = {'method': 'guarded'}
        self.settings = {'method': 'refine_guarded', 'frame_recipe': collect_selection._sampling_plan(32, 2),
                         'base_policy': collect._id(self.ancestor)}
        self.base_id = manifest.initialize(self.base, self.settings)
        collect._publish(self.base / 'base-policy.json', self.ancestor)
        (self.base / 'provenance').mkdir()
        self.setup = {'method': 'precision_refinement', 'base_policy': self.base_id,
                      'frame_recipe': self.settings['frame_recipe']}
        self.policy = collect._id(self.setup)
        self.calls = []
        self.reads = []
        self.interrupt = False
        self.changed_geometry = False
        self.model = SimpleNamespace(choose=self.choose)
        collect._chooser.cache_clear()
        for obj in (patch.object(source, 'shards', return_value=self.shards),
                    patch.object(precision_policy, 'recipe', return_value=self.setup),
                    patch.object(precision_policy, 'load', return_value=self.model),
                    patch.object(collect, 'ProjectedShardReader', side_effect=self.reader)):
            obj.start()
            self.addCleanup(obj.stop)
        self.addCleanup(collect._chooser.cache_clear)

    @staticmethod
    def doc(row):
        return f'文{row}。次の文。'

    def choose(self, record, entries):
        row = entries[0].row
        self.calls.append(row)
        for entry in entries:
            entry.recover(record['text'])
        return entries[:1]

    @staticmethod
    def groups(shard):
        return [source.Group(i, shard.first_row + i*3, 3) for i in range(4)]

    def parent_shard(self, shard, *, complete=True):
        frame = manifest.expected_frame(self.settings, shard)
        with manifest.ShardManifest(self.base, shard, self.base_id) as db:
            for g in self.groups(shard):
                if g.number not in frame:
                    db.mark_outside_frame([g])
                    continue
                row = g.first_row + 1
                doc = self.doc(row)
                end = doc.index('。') + 1
                entries = [manifest.Entry.from_text(row, 0, end, doc), manifest.Entry.from_text(row, end, len(doc), doc)]
                db.write_group(g, entries, visited_rows=g.rows)
            summary = db.summary(frame=frame)
        if complete:
            collect._publish(self.base / 'provenance' / f'{shard.number:03d}.json', {'base': summary, 'refined': summary})

    def reader(self, shard):
        groups = self.groups(shard)
        def rows(n, columns):
            self.assertEqual(columns, ('text', 'url'))
            self.reads.append((shard.number, n))
            g = groups[n]
            for row in range(g.first_row, g.first_row + g.rows):
                yield row, {'text': self.doc(row), 'url': 'https://example.invalid'}
                if self.interrupt and len(self.reads) == 2:
                    self.interrupt = False
                    raise IOError('Synthetic interrupted source range')
        if self.changed_geometry:
            groups[0] = source.Group(0, shard.first_row, 2)
        return contextlib.nullcontext(SimpleNamespace(groups=groups, rows=rows))

    def run_collector(self, **kwargs):
        with contextlib.redirect_stdout(io.StringIO()):
            return collect.collect(self.base, self.out, workers=kwargs.pop('workers', 1), **kwargs)

    def test_partial_retry_follow_and_publish_compatible_provenance(self):
        first, second = self.shards
        self.parent_shard(first)
        self.parent_shard(second, complete=False)
        self.interrupt = True
        with self.assertRaisesRegex(IOError, 'interrupted'):
            self.run_collector()
        self.assertFalse((self.out / 'provenance/000.json').exists())
        with manifest.ShardManifest(self.out, first, self.policy, readonly=True) as dst:
            self.assertEqual(len(list(dst.blocks())), 1)
        self.assertEqual(self.run_collector()['remaining_shards'], 1)
        self.assertEqual(len(self.calls), 2)
        self.assertEqual(self.reads.count((first.number, min(manifest.expected_frame(self.settings, first)))), 1)
        self.assertFalse((self.out / 'refinement.json').exists())
        with patch.object(collect.time, 'sleep', side_effect=lambda _: self.parent_shard(second)) as slept:
            final = self.run_collector(follow=True)
        slept.assert_called_once()
        self.assertEqual((final['base_sentences'], final['sentences']), (8, 4))
        inventory = manifest._inventory(self.out, self.policy, False)
        self.assertEqual((inventory['assessed_rows'], inventory['outside_frame_rows']), (12, 12))
        self.assertEqual(len(self.calls), 4)
        self.assertEqual(set(self.calls), {g.first_row+1 for s in self.shards for g in self.groups(s)
                                          if g.number in manifest.expected_frame(self.settings, s)})
        parent = manifest._inventory(self.base, self.base_id, False)
        metadata = {name: collect._read(self.out / name) for name in
                    ('policy.json', 'base-policy.json', 'refinement.json', 'provenance/000.json', 'provenance/001.json')}
        metadata['inventory.json'] = inventory
        archive_release._check_metadata(self.policy, metadata, {'policy.json': self.settings, 'inventory.json': parent}, False)
        with patch.object(collect, 'ProjectedShardReader', side_effect=AssertionError):
            self.assertEqual(self.run_collector(), final)

    def test_concurrent_shards_and_exact_reader_agree(self):
        for shard in self.shards:
            self.parent_shard(shard)
        with patch.object(collect, 'ProcessPoolExecutor', ThreadPoolExecutor):
            self.run_collector(workers=2)
        first = manifest._inventory(self.out, self.policy, False)
        self.out = self.root / 'exact'
        with patch.object(source, 'open_shard', side_effect=lambda s, read_ahead: self.reader(s)) as exact:
            self.run_collector(coalesce=False)
        self.assertEqual(exact.call_count, 2)
        self.assertEqual(manifest._inventory(self.out, self.policy, False), first)

    def test_missing_or_reordered_source_rows_and_empty_decisions(self):
        group = source.Group(0, 30, 2)
        doc = '庭の花です。'
        item = manifest.Entry.from_text(31, 0, len(doc), doc)
        choose = SimpleNamespace(choose=lambda record, entries: [])
        def reader(rows):
            return SimpleNamespace(rows=lambda n, columns: ((index, {'text': doc}) for index in rows))
        self.assertEqual(collect.checked_entries(reader([30, 31]), group, [item], choose), [])
        for rows in ([30], [31, 30], [30, 30]):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                collect.checked_entries(reader(rows), group, [item], choose)

    def test_invalid_inputs_do_not_become_finished_shards(self):
        self.parent_shard(self.shards[0])
        self.changed_geometry = True
        with self.assertRaisesRegex(ValueError, 'bounds'):
            self.run_collector()
        self.changed_geometry = False
        self.model.choose = lambda r, entries: [manifest.Entry.from_text(entries[0].row, 1, 3, r['text'])]
        with self.assertRaisesRegex(ValueError, 'new or duplicate'):
            self.run_collector()
        self.model.choose = lambda r, entries: entries + [entries[0]]
        with self.assertRaisesRegex(ValueError, 'new or duplicate'):
            self.run_collector()
        self.model.choose = lambda r, entries: entries[0].recover('different private text')
        with self.assertRaisesRegex(ValueError, 'Precision source') as err:
            self.run_collector()
        self.assertNotIn('fw2-jpn', str(err.exception))
        self.assertFalse((self.out / 'provenance/000.json').exists())
        path = self.base / 'provenance/000.json'
        src = json.loads(path.read_bytes())
        src['refined']['sentences'] += 1
        path.write_text(json.dumps(src))
        with self.assertRaisesRegex(ValueError, 'upstream shard'):
            self.run_collector()

    def test_interrupted_parent_binding_prevents_delta_reuse_after_substitution(self):
        self.parent_shard(self.shards[0])
        self.interrupt = True
        with self.assertRaises(IOError):
            self.run_collector()
        with manifest.ShardManifest(self.out, self.shards[0], self.policy) as db:
            with db.db:
                db.db.execute("UPDATE metadata SET header=? WHERE id=2", (b'changed-parent',))
        with self.assertRaisesRegex(ValueError, 'another upstream selection'):
            self.run_collector()


if __name__ == '__main__':
    unittest.main()
