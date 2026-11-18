import hashlib
import json
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import line_wrap_mask_storage as mask


class MaskStorageTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)
        self.binding = {key: ('abcd'[i] * 64) for i, key in enumerate(sorted(mask.BINDING))}
        self.groups = [(0, 'a' * 64, 4, [1, 3]), (1, 'b' * 64, 0, [])]
        catalog = patch.object(mask.source, 'shards', return_value=[SimpleNamespace(number=0, groups=2)])
        catalog.start()
        self.addCleanup(catalog.stop)

    def save(self, groups=None):
        return mask.write_shard(self.directory, 0, self.binding, self.groups if groups is None else groups)

    def test_byte_identical_parallel_retries_and_safe_aggregate(self):
        with ThreadPoolExecutor(max_workers=4) as pool:
            summaries = list(pool.map(lambda _: self.save().summary, range(12)))
        read = mask.load_shard(self.directory, 0, self.binding)
        self.assertTrue(all(v == read.summary for v in summaries))
        self.assertEqual(set(read.summary), {'shard','groups','upstream','excluded','root_sha256','binding'})
        self.assertEqual((read.summary['upstream'], read.summary['excluded']), (4,2))
        self.assertEqual(read.for_group(0,'a'*64,4), frozenset({1,3}))
        self.assertFalse(read.for_group(1,'b'*64,0))
        self.assertEqual(read.nonempty_groups(), (0,))
        read.summary['binding'].clear()
        self.assertEqual(read.summary['binding'], self.binding)
        with self.assertRaises(ValueError):
            self.save([(0,'a'*64,4,[]), self.groups[1]])
        self.assertEqual(self.save().summary, read.summary)

    def test_invalid_input_never_publishes(self):
        for groups in (self.groups[::-1], self.groups[:1], self.groups + [self.groups[1]],
                       [(False,'a'*64,4,[1]),self.groups[1]], [(0,'a'*63,4,[]),self.groups[1]],
                       [(0,'a'*64,True,[]),self.groups[1]], [(0,'a'*64,4,[True]),self.groups[1]],
                       [(0,'a'*64,4,[-1]),self.groups[1]], [(0,'a'*64,4,[4]),self.groups[1]],
                       [(0,'a'*64,4,[2,1]),self.groups[1]], [(0,'a'*64,4,[1,1]),self.groups[1]]):
            with self.subTest(groups=groups), self.assertRaises(ValueError):
                self.save(groups)
        self.assertEqual(list(self.directory.iterdir()), [])

    def test_bindings_count_checksum_and_even_resigned_corrupt_ordinals_are_rejected(self):
        r=self.save()
        with self.assertRaises(ValueError):
            mask.load_shard(self.directory,0,dict(self.binding,rule_sha256='0'*64))
        for query in ((True,'a'*64,4),(0,'c'*64,4),(0,'a'*64,3),(2,'a'*64,4)):
            with self.subTest(query=query), self.assertRaises(ValueError):
                r.for_group(*query)
        path=self.directory/'shard-000.json'
        item=json.loads(path.read_bytes())
        item['root_sha256']='0'*64
        path.write_bytes(mask.manifest.canonical(item)+b'\n')
        with self.assertRaises(ValueError): mask.load_shard(self.directory,0,self.binding)
        item['data']['groups'][0][3]=[4]
        item['root_sha256']=hashlib.sha256(mask.manifest.canonical(item['data'])).hexdigest()
        path.write_bytes(mask.manifest.canonical(item)+b'\n')
        with self.assertRaises(ValueError): mask.load_shard(self.directory,0,self.binding)


if __name__=='__main__':
    unittest.main()
