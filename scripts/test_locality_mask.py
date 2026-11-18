import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import audit_tutoring_inventory as census
import locality_mask as mask
import selection_manifest as manifest
import source_snapshot as source


class VerifiedLedger(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.a = manifest.Entry.from_text(2,0,2,"春夏秋冬")
        self.b = manifest.Entry.from_text(2,2,4,"春夏秋冬")
        field = mask.digest("synthetic fixture")
        self.rows = [[0,7,2,2,4,self.b.digest.hex(),field,field,mask.KINDS[1]]]
        summaries = []
        for shard in source.shards():
            n = shard.number
            rows = self.rows if n == 0 else []
            summaries.append({"number":n,"logical_sha256":mask.digest(n),"scanned_occurrences":2,
                              mask.KINDS[0]:0,mask.KINDS[1]:len(rows),"matched_occurrences":len(rows),
                              "entries_sha256":mask.digest(rows)})
            (self.root/f"{n:03d}.json").write_text(json.dumps(rows))
        self.proof = {"format":mask.FORMAT,"source":source.REVISION,"policy":mask.PRECISION,
                      "shards":len(summaries),"inventory_sha256":field,"registry_sha256":mask.REGISTRY_SHA,
                      "postal_zip_sha256":mask.ZIP_SHA,"surface_index_sha256":mask.INDEX_SHA,
                      "implementation_sha256":mask.software(),"includes_reserved_groups":True,
                      "scanned":2*len(summaries),"scanned_groups":len(summaries),"shortlist_occurrences":1,
                      "shortlist_documents":1,"verified":{"public_shortlist_documents":1,
                      mask.KINDS[0]:0,mask.KINDS[1]:1},"matched_occurrences":1,
                      "entries_sha256":mask.digest([v["entries_sha256"] for v in summaries]),
                      "shard_receipt_root":mask.digest([v["logical_sha256"] for v in summaries]),
                      "shard_summaries":summaries}
        (self.root/"proof.json").write_text(json.dumps(self.proof))

    def test_matching_ordinal_and_wrong_original(self):
        self.assertEqual(mask.validate_public(self.proof),self.proof)
        with mask.open_shard(self.root,0) as found:
            self.assertEqual(found.nonempty_groups(),(7,))
            self.assertEqual(found.for_group(7,[self.a,self.b]),frozenset({1}))
            self.assertEqual(found.for_group(8,[self.a]),frozenset())
            with self.assertRaises(ValueError):
                found.for_group(7,[self.a])
        (self.root/"000.json").write_text("[]")
        with self.assertRaises(ValueError):
            mask.open_shard(self.root,0)

    def test_public_binding_and_metadata_restrictions(self):
        for patch_key,bad in (("scanned",1),("matched_occurrences",True),("includes_reserved_groups",False),
                              ("surface_index_sha256","a"*64),("implementation_sha256","a"*64),
                              ("shard_receipt_root","a"*64),("entries_sha256","a"*64),("row",2)):
            proof=copy.deepcopy(self.proof)
            proof[patch_key]=bad
            with self.assertRaises(ValueError):
                mask.validate_public(proof)
        self.proof["shard_summaries"][0]["url"]="https://example.org"
        with self.assertRaises(ValueError):
            mask.validate_public(self.proof)

    def test_single_pass_census_replays_count_and_shard_digest(self):
        shard=source.Shard(0,0,"a",1000,4,2,8,"a"*64)
        # Bind to the ShardManifest structure rather than real web bytes.
        groups=(source.Group(0,0,2),source.Group(1,2,2))
        ent=manifest.Entry.from_text(2,0,2,"春夏")
        with manifest.ShardManifest(self.root,shard,mask.PRECISION) as db:
            db.mark_outside_frame([groups[0]])
            db.write_group(groups[1],[ent],visited_rows=2)
            receipt=db.summary(frame={1})
        provenance=self.root/"provenance"
        provenance.mkdir()
        (provenance/"000.json").write_text(json.dumps({"refined":receipt}))
        with (patch.object(manifest,"expected_frame",return_value={1}),
              patch.object(census.audit,"frame_group",return_value=(1,None))):
            hits,total,_=census.scan(self.root,{},[shard],{ent.digest},include_reserved=True)
            self.assertEqual(hits,{(0,1,2):[ent]})
            self.assertEqual(total["occurrences"],1)
            skipped,total,_=census.scan(self.root,{},[shard],{ent.digest},include_reserved=False)
            self.assertFalse(skipped)
            self.assertFalse(total["occurrences"])
            receipt["logical_sha256"]="0"*64
            (provenance/"000.json").write_text(json.dumps({"refined":receipt}))
            with self.assertRaises(ValueError):
                census.scan(self.root,{},[shard],{ent.digest},include_reserved=True)
