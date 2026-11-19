import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import audit_reviewed_omissions as study
from passage_methods import Fragment
import precision_preflight as preflight
import selection_manifest as manifest
import source_snapshot as source


class ReviewedOmissionsTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.precision, self.final = root/"precision", root/"final"
        self.shard = source.Shard(0, 10, "sample.parquet", 99, 4, 1, 8, "f"*64)
        self.group = source.Group(0, 10, 4)
        self.first, self.second, self.control = [manifest.Entry.from_text(row, 0, 3, text)
                                                 for row, text in [(10,"庭です"),(11,"花です"),(12,"朝です")]]
        self.targets = {self.first,self.second}
        self.enterContext(patch.object(source, "shards", return_value=[self.shard]))
        self.enterContext(patch.object(preflight, "selected_groups", return_value=(0,)))
        self.write_stage(self.precision, [self.first,self.second,self.control])
        self.write_stage(self.final, [self.control])

    def write_stage(self, path, entries):
        policy = manifest.initialize(path, {"test": path.name})
        with manifest.ShardManifest(path,self.shard,policy) as db:
            db.write_group(self.group, entries, visited_rows=4)

    def holdings(self, final=None, masks=frozenset(), approvals=(), historical=range(10,14), count=3):
        return study.check_priors_and_holdings(self.precision,final or self.final,
                    {"shards":[{"number":0,"sentences":count}]},self.targets,set(historical),masks,approvals)

    def test_checked_absences_and_whole_frame_reservation(self):
        self.assertEqual(self.holdings(), (set(range(10,14)),[2]))
        with self.assertRaisesRegex(ValueError,"eligible"):
            self.holdings(historical=[10,11])
        with self.assertRaisesRegex(ValueError,"inventory"):
            self.holdings(count=2)
        with self.assertRaisesRegex(ValueError,"overlaps"):
            self.holdings(masks={self.second})
        with self.assertRaisesRegex(ValueError,"overlaps"):
            self.holdings(approvals=[{"digest":self.first.digest.hex()}])
        with self.assertRaisesRegex(ValueError,"retained"):
            self.holdings(final=self.precision)

    def test_same_surface_elsewhere_prevents_an_unsupported_cap_claim(self):
        self.precision=self.precision.parent/"other"
        copy_at_another_row=manifest.Entry(13,0,3,self.first.digest)
        self.write_stage(self.precision,[self.first,self.second,self.control,copy_at_another_row])
        with self.assertRaisesRegex(ValueError,"repetition cap"):
            self.holdings(count=4)

    def test_resolve_requires_both_hashes_and_original_retained_arm(self):
        metadata={"frame_sha256":"frame","source_revision":"rev","child_policy":"q5"}
        drawn={"retained":[(10,0),(11,0)],"precision_omitted":[(12,0)]}
        contexts={r:([Fragment(text,0,3)],set()) for r,text in [(10,"庭です"),(11,"花です"),(12,"朝です")]}
        state=(metadata,drawn,contexts)
        labels={"retained":["malformed","malformed"],"precision_omitted":["usable"]}
        original=preflight.aggregate(state,labels)
        data={"review_frame_sha256":"frame","source_revision":"rev","precision_policy_sha256":"q5","entries":[
            {"surface_blake2b128":study.commitment(e)[0],"sentence_id_sha256":study.commitment(e)[1]} for e in self.targets]}
        self.assertEqual(study.original_targets(state,data,original),self.targets)
        for entry in (self.control,manifest.Entry(13,0,3,self.first.digest)):
            altered=copy.deepcopy(data)
            altered["entries"][0]["sentence_id_sha256"]=study.commitment(entry)[1]
            with self.assertRaisesRegex(ValueError,"original retained"):
                study.original_targets(state,altered,original)
        contexts[10][1].add(0)
        with self.assertRaisesRegex(ValueError,"privacy"):
            study.original_targets(state,data,original)

    def test_historical_proof_is_separate_and_required_only_for_its_policy(self):
        evidence=json.loads((study.DOCS/"reviewed-malformed-omissions.json").read_bytes())
        settings={"base_policy":evidence["precision_policy_sha256"],"reviewed_omissions":evidence,
                  "reviewed_omissions_sha256":study.EVIDENCE_SHA256,"reviewed_omissions_by_shard":[2]}
        original=study.reference()
        context={"precision_policy_sha256":settings["base_policy"],"panels":{},"global_retained_draw":{"drawn":12},
                 "prior_source_rows_sha256":"e"*64,study.FIELD:study.expected_summary(settings,original)}
        assembly={"reviewed_omissions_sha256":study.EVIDENCE_SHA256,"reviewed_occurrences_excluded":2}
        study.verify_portable(settings,assembly,context)
        study.verify_portable({},{},{})
        for k in (study.FIELD,"global_retained_draw","prior_source_rows_sha256"):
            bad=context.copy()
            bad.pop(k)
            with self.assertRaises(ValueError):
                study.verify_portable(settings,assembly,bad)
        bad=copy.deepcopy(context)
        bad[study.FIELD]["assembled_absent"]=1
        with self.assertRaises(ValueError):
            study.verify_portable(settings,assembly,bad)
        with self.assertRaises(ValueError):
            study.verify_portable(settings,assembly,{**context,"panels":{study.FIELD:{}}})
        with self.assertRaises(ValueError):
            study.verify_portable({},assembly,context)
        with self.assertRaises(ValueError):
            study.verify_portable({**settings,"reviewed_omissions_sha256":"0"*64},assembly,context)


if __name__ == "__main__":
    unittest.main()
