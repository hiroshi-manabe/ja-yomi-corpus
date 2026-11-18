import hashlib
import json
import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import assemble_selection as assemble
import collect_selection as collect
import selection_manifest as manifest
import source_snapshot as source


class TestAssembly(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.base = self.root/'base'
        self.dest = self.root/'assembled'
        self.catalog = [source.Shard(i, i*4, f'{i}.parquet', 128, 4, 2, 10, str(i)*64) for i in range(2)]
        self.docs = {}
        self.extra = []
        self.text = '今日は晴れました。'
        self.rare = '望遠鏡で土星の環を見ました。'
        recipe = {'frame_recipe':collect._sampling_plan(11,2)}
        self.policy = manifest.initialize(self.base,recipe)
        for s in self.catalog:
            keep, = collect.frame_groups(s,11,2)
            with manifest.ShardManifest(self.base,s,self.policy) as m:
                for i in range(2):
                    group = source.Group(i,s.first_row+i*2,2)
                    for r in range(group.first_row,group.first_row+2):
                        self.docs[r] = self.text * 2 + self.rare
                    entries = [manifest.Entry.from_text(row,start,start+len(self.text),self.docs[row])
                               for row in range(group.first_row,group.first_row+2) for start in (0,len(self.text))]
                    if i == keep:
                        m.write_group(group,entries,visited_rows=2)
                    else:
                        m.mark_outside_frame([group])
                        r = group.first_row
                        k = len(self.text)*2
                        self.extra.append(manifest.Entry.from_text(r,k,len(self.docs[r]),self.docs[r]))
        for stub in (patch.object(source,'shards',return_value=self.catalog),patch.object(source,'open_shard',side_effect=self.reader)):
            stub.start()
            self.addCleanup(stub.stop)

    @contextmanager
    def reader(self, shard, **kwargs):
        groups = [source.Group(i,shard.first_row+i*2,2) for i in range(2)]
        def rows(n,columns=('text',)):
            g = groups[n]
            for r in range(g.first_row,g.first_row+2):
                yield r,{'text':self.docs[r], 'url':'https://example.org/story'}
        yield SimpleNamespace(groups=groups,group_for_row=lambda r:groups[(r-shard.first_row)//2],rows=rows)

    def approved(self, extra):
        path = self.root/'approved.json'
        path.write_text(json.dumps({'revision':source.REVISION,'entries':[
            {'row':e.row,'start':e.start,'end':e.end,'digest':e.digest.hex(),'reason':'astronomy'} for e in extra]}))
        return path

    def test_distinct_contexts_and_extra_group_survive_freeze_replay_and_retry(self):
        path = self.approved(self.extra[:1])
        result = assemble.assemble(self.base,self.dest,limit=2,supplements=path)
        self.assertEqual((result['base_selections'], result['copies_omitted'], result['sentences']),(8,6,3))
        self.assertEqual(result['assessed_rows'],6)
        outputs = []
        for s in self.catalog:
            with manifest.ShardManifest(self.dest,s,result['policy_sha256'],readonly=True) as m:
                outputs.extend(e for _,entries,_ in m.blocks() for e in entries)
        self.assertIn(self.extra[0],outputs)
        self.assertEqual(len({e.row for e in outputs}),3)
        self.assertEqual(result,assemble.assemble(self.base,self.dest,limit=2,supplements=path))
        with self.assertRaisesRegex(ValueError,'policy.json'):
            assemble.assemble(self.base,self.dest,limit=1,supplements=path)
        policy = result['policy_sha256']
        accepted = {k:'checked' for k in ('retained_review','rejected_review','coverage_review')}
        review = {**accepted,'decision':'accept','policy_sha256':policy}
        with self.assertRaisesRegex(ValueError,'different occurrence inventory'):
            manifest.freeze(self.dest,policy,review={**review, 'inventory_sha256':'0'*64})
        self.assertFalse((self.dest/'quality-review.json').exists())
        digest = hashlib.sha256(manifest.canonical(manifest._inventory(self.dest,policy,False))).hexdigest()
        frozen = manifest.freeze(self.dest,policy,review={**review,'inventory_sha256':digest})
        self.assertEqual(frozen,manifest.verify(self.dest,policy,replay=True,workers=2))
        (self.dest/'supplements.json').write_text('{}')
        with self.assertRaisesRegex(ValueError,'Supplement evidence'):
            manifest.verify(self.dest,policy)

    def test_merge_independent_supplements_order_independently(self):
        first = self.root/"first.json"
        first.write_bytes(self.approved(self.extra[:1]).read_bytes())
        second = self.approved(self.extra[1:])
        combined = assemble.load_supplements([first,second])
        self.assertEqual(combined, assemble.load_supplements([second,first]))
        self.assertEqual(len(combined["entries"]), 2)
        self.assertEqual(len(combined["input_sha256"]), 2)
        conflicting = json.loads(first.read_bytes())
        conflicting["entries"][0]["digest"] = 'a' * 32
        second.write_text(json.dumps(conflicting))
        with self.assertRaisesRegex(ValueError, 'Conflicting evidence'):
            assemble.load_supplements([first,second])

    def test_qualified_supplement_requires_complete_page_and_publisher_receipt(self):
        import privacy_context
        import source_qualification
        e = self.extra[0]
        path = self.approved([e])
        evidence = json.loads(path.read_bytes())
        digest = lambda module: hashlib.sha256(Path(module.__file__).read_bytes()).hexdigest()
        evidence['whole_source_review_rules'] = {
            'qualification_sha256': digest(source_qualification), 'privacy_sha256': digest(privacy_context)}
        item, = evidence['entries']
        item.update(whole_source_review='accepted', automatic_source_qualified=True,
                    whole_source_sha256=hashlib.sha256(self.docs[e.row].encode()).hexdigest(),
                    source_site_sha256=hashlib.sha256(b'example.org').hexdigest(),
                    whole_source_purpose='Astronomy essay.')
        settings = {'source_qualification_sha256':digest(source_qualification),
                    'privacy_context_sha256':digest(privacy_context)}
        (self.base/'policy.json').write_text(json.dumps(settings))
        path.write_text(json.dumps(evidence))
        with patch.object(source_qualification, 'qualifies_source', return_value=True):
            located, _ = assemble._resolve_supplements(path, self.base, self.policy)
            self.assertEqual([e], next(iter(located.values())))
            (self.base/'policy.json').write_text(json.dumps({**settings,'method':'precision_refinement'}))
            with patch('precision_policy.load',return_value=SimpleNamespace(choose=lambda record,entries:[])):
                with self.assertRaisesRegex(ValueError, 'precision check'):
                    assemble._resolve_supplements(path, self.base, self.policy)
            (self.base/'policy.json').write_text(json.dumps(settings))
            item['source_site_sha256'] = 'a' * 64
            path.write_text(json.dumps(evidence))
            with self.assertRaisesRegex(ValueError, 'whole-source review'):
                assemble._resolve_supplements(path, self.base, self.policy)
            with patch.object(privacy_context, 'withheld_fragment_indices', return_value={0}):
                with self.assertRaisesRegex(ValueError, 'withheld material'):
                    assemble._resolve_supplements(path, self.base, self.policy)

    def test_external_source_is_included_in_frozen_total_and_verified_on_replay(self):
        from unittest.mock import Mock
        path = self.root/'external.json'
        path.write_text('{"example":"one reviewed sentence"}')
        verify_external = Mock(return_value={'sources':1, 'sentences':1})
        with patch.dict('sys.modules', external_selection=SimpleNamespace(verify=verify_external)):
            assembled = assemble.assemble(self.base,self.dest,limit=2,external=path)
            self.assertEqual((assembled['sentences'], assembled['external_sentences'], assembled['total_sentences']),
                             (2, 1, 3))
            self.assertTrue(verify_external.call_args_list[0].kwargs['replay'])
            policy = assembled['policy_sha256']
            inventory = manifest._inventory(self.dest,policy,False)
            review = {'policy_sha256':policy,'inventory_sha256':hashlib.sha256(manifest.canonical(inventory)).hexdigest(),
                      'decision':'accept', 'retained_review':'checked', 'rejected_review':'checked',
                      'coverage_review':'all supplemental literary sources reviewed'}
            frozen = manifest.freeze(self.dest,policy,review=review)
            self.assertEqual(frozen,manifest.verify(self.dest,policy,replay=True))
            self.assertTrue(verify_external.call_args.kwargs['replay'])
            (self.dest/'external-selection.json').write_text('{}')
            with self.assertRaisesRegex(ValueError,'External selection'):
                manifest.verify(self.dest,policy)

    def test_real_v4_credit_survives_assembly_and_external_inventory(self):
        import external_selection as external
        path = external.DEFAULT.with_name('external-selection-v4.json')
        with patch.object(external, '_replay'), patch.object(external.hoshizora_selection, 'resolve'), \
                patch.object(external.hoshizora_cc_by, 'resolve') as resolve_cc_by:
            result = assemble.assemble(self.base, self.dest, limit=2, external=path)
        resolve_cc_by.assert_called_once()
        companion = json.loads((self.dest / 'external-selection.json').read_bytes())
        self.assertEqual(companion, json.loads(path.read_bytes()))
        with self.subTest('source credit in distributable companion'):
            self.assertIn('読み', companion['hoshizora_cc_by']['attribution']['changes'])
        self.assertEqual((result['external_sources'], result['external_sentences'], result['total_sentences']),
                         (4, 4, result['sentences'] + 4))
        self.assertEqual(json.loads((self.dest / 'policy.json').read_bytes())['external_selection_sha256'],
                         external.V4_COMPANION_SHA256)

    def test_wrong_source_digest_refused_before_persisting(self):
        e = self.extra[0]
        wrong = manifest.Entry(e.row,e.start,e.end,b'X'*16)
        with self.assertRaisesRegex(ValueError,'Source text differs'):
            assemble.assemble(self.base,self.dest,limit=2,supplements=self.approved([wrong]))
        self.assertFalse(self.dest.exists())

    def test_preserves_protected_copy_and_is_independent_of_iteration_order(self):
        coordinates = [(1,0,1),(1,5,6),(1,10,11),(2,0,1),(3,0,1)]
        keep = {(1,10,11)}
        a = assemble._select_contexts(coordinates,keep,3,27)
        self.assertEqual(a,assemble._select_contexts(list(reversed(coordinates)),keep,3,27))
        self.assertTrue(keep <= a)
        self.assertEqual({1,2,3},{r for r,_,_ in a})


if __name__=='__main__':
    unittest.main()
