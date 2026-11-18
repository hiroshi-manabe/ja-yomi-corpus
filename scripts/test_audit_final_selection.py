import random
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from contextlib import nullcontext

import audit_final_selection as audit
import selection_manifest as manifest
import source_snapshot as source


class FinalAuditTest(unittest.TestCase):
    def test_combined_review_history_covers_searches_and_approved_pages(self):
        with (patch.object(audit, 'prior_review_rows', return_value={21, 22}),
              patch('context_review_history.reserved_rows', return_value=frozenset({22, 23})),
              patch('supplement_review_frames.reserved_rows', return_value=frozenset({24}))):
            history = audit.final_review_history(None, {}, {}, [{'row': 25}, {'row': 25}])
        self.assertEqual(history, {21, 22, 23, 24, 25})

    def test_final_review_reserves_entire_pages_from_the_bound_supplement(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            entries = [{'row': 17, 'start': 0, 'end': 4}, {'row': 17, 'start': 10, 'end': 13},
                       {'row': 28, 'start': 5, 'end': 8}]
            approved = {'revision': source.REVISION, 'entries': entries}
            settings = {'source': source.REVISION, 'supplement_sha256': hashlib.sha256(manifest.canonical(approved)).hexdigest()}
            path = directory/'supplements.json'
            path.write_text(json.dumps(approved))
            self.assertEqual(audit.additional_final_reservations(settings, audit.supplemental_approvals(directory, settings)),
                             {17, 28})
            entries[0]['row'] = 18
            path.write_text(json.dumps(approved))
            with self.assertRaises(ValueError):
                audit.supplemental_approvals(directory, settings)
            self.assertEqual(audit.supplemental_approvals(None, {}), [])

    def test_uniform_ranks_use_every_occurrence_and_an_incomplete_shard_cannot_bind(self):
        with tempfile.TemporaryDirectory() as temp:
            dest=Path(temp)
            policy=manifest.initialize(dest,{'method':'audit-test'})
            catalog=[source.Shard(i,i*4,f'{i}.parquet',100,4,2,8,str(i)*64) for i in range(2)]
            expected=[]
            with patch.object(source,'shards',return_value=catalog):
                for s in catalog:
                    with manifest.ShardManifest(dest,s,policy) as out:
                        for g in range(2):
                            if s.number==1 and g==1:
                                with self.assertRaises(ValueError):
                                    audit.retained_frame(dest,3,91)
                            first=s.first_row+2*g
                            group=source.Group(g,first,2)
                            entries=[manifest.Entry.from_text(r,0,3,'こんにちは') for r in range(first,first+2) if r%3]
                            out.write_group(group,entries,visited_rows=2)
                            expected.extend(entries)
                inventory,selected=audit.retained_frame(dest,3,91)
                given=sorted(random.Random(91).sample(range(len(expected)),3))
                self.assertEqual(inventory['sentences'],len(expected))
                self.assertEqual(set(selected),{expected[i] for i in given})

    def test_final_and_prospective_groups_are_disjoint_for_every_production_shard(self):
        recipe={'frame_recipe':{'seed':2026111917,'stride':64}}
        for shard in source.shards():
            distinct={audit.frame_group(shard,recipe,**kwargs)[0] for kwargs in
                      ({},{'prospective':True},{'final':True})}
            self.assertEqual(len(distinct),3)

    def test_short_shard_reuses_only_unreviewed_register_documents(self):
        recipe={'frame_recipe':{'seed':2026111917,'stride':64}}
        shard=source.shards()[-1]
        group_id,rng=audit.frame_group(shard,recipe,prospective=True)
        self.assertEqual(group_id,audit.register_group(shard)[0])
        group=source.Group(group_id,shard.first_row,1000)
        historical=audit.register_overlap(shard,group)
        available=sorted(set(range(group.first_row,group.first_row+group.rows))-historical)
        drawn=set(rng.sample(available,audit.PROSPECTIVE_PER_SHARD))
        self.assertEqual(len(historical),24)
        self.assertFalse(drawn & historical)

    def test_released_smoke_documents_are_held_out_of_global_and_rejected_audits(self):
        recipe={'frame_recipe':{'seed':2026111917,'stride':64}}
        shard=source.shards()[0]
        n=min(manifest.expected_frame(recipe,shard))
        group=source.Group(n,1000,1000)
        skip=set(range(1000,1020))
        rows=audit.precision_smoke_rows(shard,group,recipe,skip)
        self.assertEqual(len(rows),32)
        self.assertFalse(rows & skip)
        self.assertFalse(audit.precision_smoke_rows(shard,source.Group(n+1,0,100),recipe,skip))

    def test_reviewed_substitutes_are_excluded_from_both_final_pools(self):
        self.assertEqual(len(audit.reviewed_substitute_rows()), 25)
        shard = source.Shard(1,101,'fixture',100,3,1,8,'0'*64)
        group = source.Group(0,101,3)
        reader = SimpleNamespace(groups=[group],rows=lambda *args: [(r, {}) for r in (101,102,103)])
        with (patch.object(audit,'reviewed_substitute_rows',return_value={102}),
              patch.object(audit,'policy',return_value=({},'fixture')),
              patch.object(audit,'bounded_tuning_rows',return_value=set()),
              patch.object(audit,'register_prior_exclusions',return_value=set()),
              patch.object(source,'shards',return_value=[]),
              patch.object(audit,'frame_group',return_value=(0,random.Random(7))),
              patch.object(source,'open_shard',return_value=nullcontext(reader))):
            # The global sample rejects any document in this set before opening its original text.
            self.assertEqual(audit.prior_review_rows(None,{}), {102})
            self.assertEqual(set(audit.read_audit_shard(shard,{},set(),final=True)[2]), {101,103})
            self.assertEqual(set(audit.read_audit_shard(shard,{},set())[2]), {101,102,103})

    def test_external_stratum_has_a_separate_checked_content_digest_and_count(self):
        with tempfile.TemporaryDirectory() as temp:
            directory=Path(temp)
            data={'records':['x']}
            settings={'external_selection_sha256':hashlib.sha256(manifest.canonical(data)).hexdigest()}
            (directory/'external-selection.json').write_text(json.dumps(data))
            inventory={'sentences':5,'external_sentences':1,'external_sources':1,'total_sentences':6}
            module=SimpleNamespace(verify=lambda obj,replay:{'sentences':1,'sources':1})
            with patch.dict(sys.modules,{'external_selection':module}):
                self.assertTrue(audit.external_population(directory,settings,inventory)['separate_review'])
                with self.assertRaises(ValueError):
                    audit.external_population(directory,settings,dict(inventory,total_sentences=7))
                (directory/'external-selection.json').write_text('{}')
                with self.assertRaises(ValueError):
                    audit.external_population(directory,settings,inventory)

    def test_second_stage_checks_parent_and_child_and_splits_caps_from_quality(self):
        with tempfile.TemporaryDirectory() as temp:
            q4,q5,final=(Path(temp)/name for name in ('qualified','precision','assembled'))
            orig={'source':'s','frame_recipe':{'seed':12},'method':'refine_guarded'}
            q4_digest=manifest.initialize(q4,orig)
            new=dict(orig,method='precision_refinement',base_policy=q4_digest)
            q5_digest=manifest.initialize(q5,new)
            (q5/'base-policy.json').write_bytes(manifest.canonical(orig))
            manifest.initialize(final,{'method':'limit_identical_surfaces','base_policy':q5_digest})
            self.assertEqual(audit.validate_precision_chain(q4,q5,final),q5_digest)
            (q5/'base-policy.json').write_bytes(b'{}')
            with self.assertRaises(ValueError):
                audit.validate_precision_chain(q4,q5,final)
        self.assertEqual(audit.disposition(1,{1},{1},{1},set()),'precision_quality_excluded')
        self.assertEqual(audit.disposition(1,{1},{1},{1},{1}),'identical_surface_omitted')
        self.assertEqual(audit.disposition(1,{1},{1},{1},{1},True),'line_wrap_excluded')
        self.assertEqual(audit.disposition(1,{1},{1},{1},set(),True),'precision_quality_excluded')
        self.assertEqual(audit.disposition(1,{1},set(),set(),set()),'document_cap_omitted')
        self.assertEqual(audit.disposition(1,set(),set(),set(),set()),'quality_excluded')
        self.assertEqual(audit.disposition(1,{1},{1},set(),set()),'downstream_quality_excluded')

    def test_boundary_omissions_are_verified_against_both_actual_inventories(self):
        shard = source.Shard(0, 0, 'fixture', 100, 1, 1, 8, '0'*64)
        group = source.Group(0, 0, 1)
        entry = manifest.Entry.from_text(0, 0, 2, '文。')
        proof = {'excluded': 1}
        mask = SimpleNamespace(nonempty_groups=lambda: [0], for_group=lambda group, items: [])
        module = SimpleNamespace(verify=lambda *args: proof, open_shard=lambda *args: nullcontext(mask))
        with (tempfile.TemporaryDirectory() as tmp, patch.dict(sys.modules, line_wrap_mask=module),
              patch.object(source, 'shards', return_value=[shard])):
            parent = Path(tmp)/'parent'
            parent_id = manifest.initialize(parent, {'method': 'test'})
            with manifest.ShardManifest(parent, shard, parent_id) as writer:
                writer.write_group(group, [entry], visited_rows=1)
            for label, selected in [('correct', []), ('incorrect', [entry])]:
                final = Path(tmp)/label
                final_id = manifest.initialize(final, {'method': label})
                with manifest.ShardManifest(final, shard, final_id) as writer:
                    writer.write_group(group, selected, visited_rows=1)
                if selected:
                    with self.assertRaisesRegex(ValueError, 'conflicts'):
                        audit.verified_line_wrap_exclusions(tmp, parent, parent_id, final, proof)
                else:
                    self.assertEqual(audit.verified_line_wrap_exclusions(tmp, parent, parent_id, final, proof), {entry})
                    with self.assertRaisesRegex(ValueError, 'final policy'):
                        audit.verified_line_wrap_exclusions(tmp, parent, parent_id, final, {'excluded': 0})

    def test_second_stage_privacy_applies_even_to_sources_with_no_entries(self):
        from audit_precision_eligibility import replay
        policy=SimpleNamespace(privacy_hold=lambda text:text.startswith('hidden'),
                               choose=lambda record,entries:entries[:1])
        rows=[(10,{'text':'hidden context'},[]),(11,{'text':'abcdef'},[(0,2),(2,4)])]
        self.assertEqual(list(replay(policy,rows,manifest)),[(10,True,[]),(11,False,[(0,2)])])
        policy.choose=lambda record,entries:[manifest.Entry.from_text(10,0,3,record['text'])]
        with self.assertRaises(ValueError):
            list(replay(policy,rows,manifest))

    def test_additional_privacy_holds_are_applied_only_when_in_the_archived_recipe(self):
        with patch('source_qualification.qualifies_source',return_value=True), \
                patch('youth_source_review.needs_youth_privacy_review',return_value=True):
            self.assertTrue(audit.allowed_source('合成した短文です。',{}))
            self.assertFalse(audit.allowed_source('合成した短文です。',{'final_checks':{}}))

    def test_privacy_receipts_have_no_coordinates_even_when_final_selected_source_is_disqualified(self):
        state=({'scope':'actual_complete_manifest'},{'retained':[(20,0)]},{20:((),{0})})
        result=audit.report(state,{'retained':['privacy']})
        self.assertEqual(result['panels']['retained']['receipts'],[])
        self.assertTrue(result['panels']['retained']['aggregate_only'])
        audit.verify_report(state,result)
        with self.assertRaises(ValueError):
            audit.report(state,{'retained':['usable']})


if __name__=='__main__':
    unittest.main()
