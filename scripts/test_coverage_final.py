import gzip
import json
from contextlib import nullcontext
from unittest.mock import patch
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

    def test_expressive_ending_probes_use_the_original_center_and_preserve_the_matched_study(self):
        probes = {name:coverage.FORM_PROBES["expressive_ending/" + name] for name in coverage.COLLOQUIAL_ENDINGS}
        samples = {
            "うれしいよっ！（笑）": "small_tsu_at_end",
            "後で教えてね～。」 ": "hiragana_plus_length_mark_at_end",
            "明日も楽しみだなぁ。ｗ": "hiragana_plus_small_vowel_at_end",
            "あっ、そうなんだね。": None,
            "しっかり考えた。": None,
            "ミルクティー。": None,
            "よっ" + "w"*1000 + "後": None,
        }
        for text, expected in samples.items():
            self.assertEqual([name for name, pattern in probes.items() if pattern.search(text)],
                             [expected] if expected else [])
        self.assertFalse(any(k.startswith("expressive_ending/") for k in coverage.MATCHED_FORM_PROBES))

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

    def test_narrow_terms_are_exact_and_separate_from_matched_probes(self):
        terms = ("地方交付税", "選挙権", "文字コード", "データベース監査", "半導体",
                 "セル・ライブラリ", "セルライブラリ", "脚本", "映画祭", "時代考証")
        probes = {term: coverage.FORM_PROBES["follow_up_spelling/" + term] for term in terms}
        for term in terms:
            self.assertEqual([name for name, regex in probes.items() if regex.search(term)], [term])
            self.assertNotIn("follow_up_spelling/" + term, coverage.MATCHED_FORM_PROBES)
        self.assertFalse(any(regex.search("セル･ライブラリ") for regex in probes.values()))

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

    def test_assembled_coverage_reuses_web_cache_and_counts_only_external_centers(self):
        import external_selection
        import source_snapshot as source
        import selection_manifest as manifest

        table={"frequent":{k:[5,5.] for k in ('pair/日本','pair/六倍','pair/商品','pair/行政')}}
        works=[('a','https://www.aozora.gr.jp/1','日本でも六倍です。'),
               ('b','https://publisher.aozora.gr.jp/2','日本と六倍です。'),
               ('c','https://slib.net/3','日本の映画祭です。')]
        resolved=[{"origin":"test","work_id":w,"source_url":url,"surface":text,"start":1,"end":1+len(text),
                   "paragraph":"行政にある対象外の記述。"} for w,url,text in works]
        companion={"fixture":"three selected centers"}
        settings={"external_selection_sha256":hashlib.sha256(manifest.canonical(companion)).hexdigest()}
        shard=source.Shard(0,0,'sample.parquet',100,2,1,8,'0'*64)
        group=source.Group(0,0,2)
        texts=('日本の商品です。未選定部分には六倍や行政。','日本の映画祭です。')
        urls=('https://news.aozora.gr.jp/1','https://site.example/2')

        class Reader:
            groups=[group]
            def rows(self,number,columns):
                return enumerate({"text":text,"url":u} for text,u in zip(texts,urls))

        with tempfile.TemporaryDirectory() as tmp, patch.object(source,'shards',return_value=[shard]), \
                patch.object(external_selection,'verify',return_value={"sentences":3,"sources":3}), \
                patch.object(external_selection,'resolve',return_value=resolved) as resolve:
            where=Path(tmp)/'candidate'
            policy=manifest.initialize(where,settings)
            (where/'external-selection.json').write_text(json.dumps(companion))
            entries=[manifest.Entry.from_text(i,0,t.index('。')+1,t) for i,t in enumerate(texts)]
            with manifest.ShardManifest(where,shard,policy) as handle:
                handle.write_group(group,entries,visited_rows=2)
            cache=Path(tmp)/'checkpoints'
            legacy_program="268e5a46d222cb8013144ab4424d2ede9308a352d3cee0a70294d347195ea867"
            self.assertEqual(coverage.web_cache_program(),legacy_program)
            with patch.object(source,'open_shard',return_value=nullcontext(Reader())) as opened:
                with patch.object(coverage,'web_cache_program',return_value=legacy_program):
                    report=coverage.assess(where,table,1,checkpoints=cache)
                self.assertEqual(opened.call_count,1)
            self.assertEqual(resolve.call_count,1)
            with patch.object(source,'open_shard',side_effect=AssertionError('replayed cached FineWeb2')):
                self.assertEqual(coverage.assess(where,table,1,checkpoints=cache),report)
                subreport=coverage.assess(where,table,1,numbers=[0],checkpoints=cache)
                self.assertNotIn('assembled_coverage',subreport)
                self.assertEqual(resolve.call_count,2)
            full=report['assembled_coverage']
            self.assertEqual(report['sentences_replayed'],2)
            self.assertEqual(report['reading_and_genre_probes']['long_form/六倍']['occurrences'],0)
            self.assertEqual(full['combined']['sentences_replayed'],5)
            self.assertEqual(full['combined']['contributing_documents'],5)
            self.assertEqual(full['external']['publisher_sites'],['aozora.gr.jp','slib.net'])
            self.assertEqual(full['external']['selection_sha256'],settings['external_selection_sha256'])
            self.assertEqual(full['external']['contributing_works'],3)
            changes=full['external_form_and_probe_contributions']
            festival = changes['probe/follow_up_spelling/映画祭']
            self.assertEqual(festival['fineweb2'], {'occurrences':1, 'documents':1, 'sites_capped_at_four':1})
            self.assertEqual(festival['external'], {'occurrences':1, 'documents':1, 'sites_capped_at_four':1})
            self.assertEqual(festival['combined'], {'occurrences':2, 'documents':2, 'sites_capped_at_four':2})
            self.assertEqual(changes['pair/日本']['combined'],{'occurrences':5,'documents':5,'sites_capped_at_four':3})
            self.assertEqual(changes['pair/日本']['external']['sites_capped_at_four'],2)
            self.assertEqual(changes['pair/六倍']['combined'],{'occurrences':2,'documents':2,'sites_capped_at_four':1})
            self.assertEqual(full['newly_observed_reference_forms'],['pair/六倍'])
            self.assertIn('long_form/六倍',full['newly_observed_probes'])
            self.assertEqual(full['combined']['reference_forms_in_fewer_than_four_sites']['pair/行政']['occurrences'],0)
            self.assertNotIn('pair/行政',changes)
            self.assertEqual(report['reference_forms_in_fewer_than_four_sites']['pair/日本']['sites_capped_at_four'],2)
            self.assertEqual(full['combined']['tracked_reference_forms']['pair/日本']['selection_per_10000'],6250.0)

    def test_absent_companion_and_wrong_digest_or_inventory(self):
        import external_selection
        with tempfile.TemporaryDirectory() as tmp:
            where=Path(tmp)
            with patch.object(external_selection,'resolve',side_effect=AssertionError('unbound companion fetched')):
                extra=coverage.external_counts(where,{},{"sentences":7},set())
                from collections import Counter
                base={"sentences_replayed":7, "contributing_documents":3, "documents_without_hostname":0}
                empty=coverage.assembled_metrics({"frequent":{}},Counter(),Counter(),{},base,extra)
                self.assertEqual(empty['combined']['sentences_replayed'],7)
                self.assertEqual(empty['combined']['contributing_documents'],3)
                self.assertEqual(empty['newly_observed_reference_forms'],[])
                self.assertEqual(extra[3],{'selection_sha256':None,'sentences_replayed':0,
                                          'contributing_works':0,'publisher_sites':[]})
                with self.assertRaisesRegex(ValueError,'totals'):
                    coverage.external_counts(where,{},{"sentences":7,"total_sentences":8},set())
                (where/'external-selection.json').write_text('{}')
                with self.assertRaisesRegex(ValueError,'policy'):
                    coverage.external_counts(where,{'external_selection_sha256':'bad'},{"sentences":7},set())
            (where/'external-selection.json').unlink()
            with self.assertRaises(FileNotFoundError):
                coverage.external_counts(where,{'external_selection_sha256':'bad'},{"sentences":7},set())


if __name__ == '__main__':
    unittest.main()
