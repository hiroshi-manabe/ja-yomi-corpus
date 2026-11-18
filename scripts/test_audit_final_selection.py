import random
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import audit_final_selection as audit
import selection_manifest as manifest
import source_snapshot as source


class FinalAuditTest(unittest.TestCase):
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
