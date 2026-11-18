import gzip
import hashlib
import tempfile
import unittest
from pathlib import Path

import coverage_final as coverage


class CoverageTest(unittest.TestCase):
    def test_no_pair_across_punctuation_or_newline_and_preserve_lone_kanji(self):
        items = list(coverage.forms('持ち上げる。日本\n社会 アプリ･ソフト'))
        self.assertIn('kanji/持', items)
        self.assertIn('kanji/上', items)
        self.assertIn('pair/日本', items)
        self.assertIn('pair/社会', items)
        self.assertNotIn('pair/本社', items)
        self.assertIn('katakana/アプリ', items)

    def test_cached_statistics_are_bound_to_inventory_and_reference(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"stats.gz"
            stats = {"logical_sha256":"source-shard","counts":{"pair/教育":2}}
            digest = hashlib.sha256(coverage.manifest.canonical(stats)).hexdigest()
            obj = {"plan_sha256":"reference","statistics_sha256":digest,"statistics":stats}
            path.write_bytes(gzip.compress(coverage.manifest.canonical(obj)))
            self.assertEqual(coverage.read_checkpoint(path,"reference","source-shard"),stats)
            with self.assertRaisesRegex(ValueError, "checkpoint"):
                coverage.read_checkpoint(path,"other","source-shard")
            with self.assertRaisesRegex(ValueError, "checkpoint"):
                coverage.read_checkpoint(path,"reference","changed")
            stats["counts"].clear()
            path.write_bytes(gzip.compress(coverage.manifest.canonical(obj)))
            with self.assertRaisesRegex(ValueError, "checkpoint"):
                coverage.read_checkpoint(path,"reference","source-shard")

    def test_capped_union_distinguishes_three_hosts_from_four(self):
        sites = {}
        coverage.merge_sites(sites,'a',['x','y'])
        coverage.merge_sites(sites,'a',['y','z'])
        self.assertEqual(len(sites['a']),3)
        coverage.merge_sites(sites,'a',['w'])
        self.assertIsNone(sites['a'])
        coverage.merge_sites(sites,'a',['v'])
        self.assertIsNone(sites['a'])
        coverage.merge_sites(sites,'b',None)
        self.assertIsNone(sites['b'])
        self.assertEqual(coverage.site_hash('https://blog.example.co.jp/1'),
                         coverage.site_hash('https://www.example.co.jp/2'))
        self.assertIsNone(coverage.site_hash('https://['))


if __name__ == '__main__':
    unittest.main()
