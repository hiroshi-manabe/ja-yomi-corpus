"""Exercise private shard archiving and interrupted read-back against a local transport."""

import json
import shutil
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import archive_candidate as task
import archive_checkpoint
import collect_selection
import selection_manifest as manifest
import source_snapshot as source


class ArchiveTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.candidate = self.root / 'candidates'
        self.remote = self.root / 'fake-r2'
        self.policy = manifest.initialize(self.candidate, {'frame_recipe': collect_selection._sampling_plan(100, 1)})
        self.shards = [source.Shard(i, 2*i, f'{i}.parquet', 99, 2, 2, 8, f'{i:064x}') for i in range(3)]
        catalog = patch.object(source, 'shards', return_value=self.shards)
        catalog.start()
        self.addCleanup(catalog.stop)
        transport = patch.object(archive_checkpoint.subprocess, 'run', side_effect=self.transport)
        transport.start()
        self.addCleanup(transport.stop)
        self.calls = []
        self.corrupt = False

    def transport(self, args, check):
        self.assertTrue(check)
        self.assertEqual(args[0:3], ['local-test', 'r2', 'object'])
        self.assertEqual(args[-1], '--remote')
        action, key = args[3:5]
        self.calls.append((action, key))
        remote = self.remote / key
        local = Path(args[6])
        if action == 'put':
            remote.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(local, remote)
        elif action == 'get':
            shutil.copyfile(remote, local)
            if self.corrupt and key.endswith('.sqlite'):
                local.write_bytes(b'incomplete')
        else:
            self.fail(action)

    def write(self, n, groups):
        shard = self.shards[n]
        with manifest.ShardManifest(self.candidate, shard, self.policy) as m:
            for g in groups:
                row = shard.first_row + g
                entries = [manifest.Entry.from_text(row, 0, 5, 'ここは海。')]
                m.write_group(source.Group(g, row, 1), entries, visited_rows=1)

    def batch(self, limit=None):
        return task.archive_completed(self.candidate, limit=limit, wrangler='local-test')

    def test_incremental_verified_receipts_and_restorable_coordinate_only_snapshot(self):
        self.write(0, [0])
        self.write(1, [0, 1])
        self.write(2, [0, 1])
        with sqlite3.connect(self.candidate / 'shard-001.sqlite') as db:
            db.execute('CREATE TABLE scratch (note)')
            db.execute('INSERT INTO scratch VALUES (?)', ('SHOULD-NOT-BE-UPLOADED',))
        self.assertFalse(self.batch(limit=0)['new_shards'])
        self.assertFalse(self.calls)
        first = self.batch(limit=1)
        self.assertEqual(first['new_shards'], [1])
        self.assertEqual([verb for verb, _ in self.calls], ['put', 'get', 'put', 'get'])
        receipts = Path(first['receipts'])
        r = json.loads((receipts / 'shard-001.sqlite.receipt.json').read_bytes())
        self.assertEqual(r['identity']['policy_sha256'], self.policy)
        obj = r['object']
        archived = self.remote / obj['bucket'] / obj['key']
        self.assertEqual(obj['sha256'], archive_checkpoint.checksum(archived))
        self.assertNotIn(b'SHOULD-NOT-BE-UPLOADED', archived.read_bytes())
        self.assertNotIn('ここは海。'.encode(), archived.read_bytes())
        with manifest.ShardManifest(archived.parent, self.shards[1], self.policy, readonly=True) as m:
            self.assertEqual(m.summary(frame={0, 1})['logical_sha256'], r['identity']['logical_sha256'])
        self.assertTrue((self.candidate / 'shard-001.sqlite').is_file())
        self.write(0, [1])
        self.assertEqual(self.batch()['new_shards'], [0, 2])
        self.calls.clear()
        self.assertFalse(self.batch()['new_shards'])
        self.assertFalse(self.calls)
        r['identity']['logical_sha256'] = '0' * 64
        (receipts / 'shard-001.sqlite.receipt.json').write_text(json.dumps(r))
        with self.assertRaisesRegex(ValueError, 'identity'):
            self.batch()
        self.assertFalse(self.calls)

    def test_corrupt_remote_readback_is_retried_and_source_corruption_fails_closed(self):
        self.write(0, [0])
        self.assertFalse(self.batch()['new_shards'])
        self.assertFalse(self.calls)
        self.write(0, [1])
        self.corrupt = True
        with self.assertRaisesRegex(IOError, 'read-back'):
            self.batch()
        self.assertFalse(list(self.candidate.rglob('shard-*.receipt.json')))
        self.corrupt = False
        self.calls.clear()
        self.assertEqual(self.batch()['new_shards'], [0])
        self.assertEqual([a for a, _ in self.calls], ['put', 'get'])
        self.calls.clear()
        with sqlite3.connect(self.candidate / 'shard-000.sqlite') as db:
            db.execute('UPDATE groups SET selections=20 WHERE group_id=0')
        with self.assertRaisesRegex(ValueError, 'count'):
            self.batch()
        self.assertFalse(self.calls)


if __name__ == '__main__':
    unittest.main()
