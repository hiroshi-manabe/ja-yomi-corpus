import copy
import json
import shutil
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import archive_candidate
import archive_checkpoint
import collect_selection
import precision_recovery as recovery
import selection_manifest as manifest
import source_snapshot as source


def write(path, value):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_bytes(manifest.canonical(value)+b"\n")


class TestRecovery(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.q2, self.q4, self.q5 = (self.root/name for name in ("q2","q4","q5"))
        self.prefix, self.index = 1, self.root/"index.json"
        self.bucket = self.root/"fake-r2"/archive_candidate.BUCKET
        self.shards = [source.Shard(i,2*i,f"{i}.parquet",100,2,1,8,f"{i:064x}") for i in range(2)]
        self.enterContext(patch.object(source,"shards",return_value=self.shards))
        frame = collect_selection._sampling_plan(100,1)
        base = {"method":"guarded","frame_recipe":frame}
        self.ids = []
        previous = None
        for directory, method, count in ((self.q2,"guarded",3),(self.q4,"refine_guarded",2),(self.q5,"precision_refinement",1)):
            settings = {**base,"method":method}
            if previous:
                settings["base_policy"] = previous["policy_sha256"]
                write(directory/"base-policy.json",prior_settings)
            policy = manifest.initialize(directory,settings)
            self.ids.append(policy)
            for sh in self.shards:
                group=source.Group(0,sh.first_row,sh.rows)
                values = [manifest.Entry.from_text(sh.first_row, i, i+1, "日本語") for i in range(count)]
                with manifest.ShardManifest(directory,sh,policy) as db:
                    db.write_group(group,values,visited_rows=group.rows)
            current = manifest._inventory(directory,policy,False)
            if previous:
                for n,(a,b) in enumerate(zip(previous['shards'],current['shards'],strict=True)):
                    write(directory/'provenance'/f'{n:03d}.json',{'base':a,'refined':b})
                if directory == self.q4:
                    write(directory/"refinement.json",{
                        "state":"candidate","base_policy":previous['policy_sha256'],"policy_sha256":policy,
                        "shards":2,"base_sentences":previous['sentences'],"sentences":current['sentences'],
                        "base_inventory_sha256":recovery.fingerprint(previous),"inventory_sha256":recovery.fingerprint(current)})
            fixed={"policy_sha256":policy,"inventory_sha256":recovery.fingerprint(current),"sentences":current["sentences"]}
            previous,prior_settings = current,settings
            if directory == self.q2:
                self.enterContext(patch.object(recovery,"GUARDED",fixed))
            elif directory == self.q4:
                self.enterContext(patch.object(recovery,"POLISHED",fixed))
        self.enterContext(patch.object(recovery,"PRECISION",self.ids[-1]))
        self.enterContext(patch.object(recovery,"POLICY_OBJECT_SHA",archive_checkpoint.checksum(self.q5/"policy.json")))
        self.enterContext(patch.object(recovery,"POLICY_BYTES",(self.q5/"policy.json").stat().st_size))
        # Material never eligible for archiving that coexists with real stage files.
        for stage in (self.q4,self.q5):
            with sqlite3.connect(stage/"shard-000.sqlite") as db:
                db.execute("create table scratch(secret text)")
                db.execute("insert into scratch values ('never-index-or-restore-this')")
            write(stage/"private-audit.json",{"text":"never-index-or-restore-this"})
        with patch.object(archive_checkpoint.subprocess,"run",side_effect=self.transport):
            self.assertEqual(archive_candidate.archive_completed(self.q5,limit=1,wrangler="test")["new_shards"],[0])

    def transport(self,args,check):
        self.assertTrue(check)
        verb,key=args[3:5]
        remote=self.root/"fake-r2"/key
        local=Path(args[6])
        if verb=="put":
            remote.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(local,remote)
        else:
            self.assertEqual(verb,"get")
            shutil.copyfile(remote,local)

    def build(self):
        return recovery.build(self.q5,self.q4,self.prefix,self.index)["index_bytes_sha256"]

    def test_restore_is_native_complete_source_free_resumable_prefix(self):
        digest=self.build()
        self.assertEqual(digest,self.build())
        archive=json.loads(self.index.read_bytes())
        self.assertNotIn("never-index",str(archive))
        self.assertNotIn("https:",str(archive))
        self.assertNotIn("spans",str(archive))
        self.assertEqual(len(archive['shards']),1)
        out=self.root/"restored"/"candidate-05-precision"/"candidates"
        with (patch.object(recovery.collect_precision,"ProjectedShardReader",side_effect=AssertionError("source read")),
              patch.object(recovery.collect_precision.source,"open_shard",side_effect=AssertionError("source read")),
              patch.object(recovery.collect_precision,"_chooser",side_effect=AssertionError("model init")),
              patch.object(recovery.archive_release,"_get",side_effect=AssertionError("cloud read"))):
            index,_=recovery.verified_index(self.index,digest,self.q4)
            self.assertEqual(index['prefix'],1)
            result=recovery.restore(self.index,digest,self.q4,out,objects=self.bucket)
            self.assertEqual(result['complete_q5_prefix'],1)
            again=recovery.collect_precision.collect_shard(self.q4,out,recovery.read(out/'policy.json'),self.ids[-1],self.shards[0])
            self.assertEqual(again,archive["shards"][0]["provenance"])
        self.assertFalse((out/"refinement.json").exists())
        self.assertFalse((out/"shard-001.sqlite").exists())
        self.assertFalse((out/"freeze.json").exists())
        self.assertNotIn(b"never-index", (out/"shard-000.sqlite").read_bytes())
        self.assertFalse((out/"private-audit.json").exists())
        self.assertEqual((out/"base-policy.json").read_bytes(),(self.q4/"policy.json").read_bytes())
        self.assertTrue((out/"r2-archive"/self.ids[-1]/"shard-000.sqlite.receipt.json").is_file())
        with self.assertRaises(FileExistsError):
            recovery.restore(self.index,digest,self.q4,out,objects=self.bucket)

    def test_input_commitment_and_known_lineage_and_metadata_allowlist(self):
        digest=self.build()
        with self.assertRaisesRegex(ValueError,"commitment"):
            recovery.verified_index(self.index,"a"*64,self.q4)
        clean=recovery.read(self.index)
        for mutate in (
                lambda d:d["shards"][0]["provenance"]["refined"].update(raw="never-index"),
                lambda d:d["shards"][0]["archive_receipt"]["object"].update(key="../outside"),
                lambda d:d["shards"][0]["provenance"]["refined"].update(number=False),
                lambda d:d.update(prefix=True),
                lambda d:d["policy_receipt"]["object"].update(extra_private_data="never-index")):
            with self.subTest(mutate=mutate):
                obj=copy.deepcopy(clean)
                mutate(obj)
                write(self.index,obj)
                with self.assertRaises(ValueError):
                    recovery.verified_index(self.index,archive_checkpoint.checksum(self.index),self.q4)
        write(self.index,clean)
        prov=self.q4/'provenance/001.json'
        ancestor=recovery.read(prov)
        ancestor["base"]["logical_sha256"]="0"*64
        write(prov,ancestor)
        with self.assertRaisesRegex(ValueError,"Q2"):
            recovery.verified_index(self.index,digest,self.q4)

    def test_missing_receipt_and_corrupt_object_never_publish_partial_state(self):
        with self.assertRaises(FileNotFoundError):
            recovery.build(self.q5,self.q4,2,self.index)
        self.assertFalse(self.index.exists())
        digest=self.build()
        row=recovery.read(self.index)["shards"][0]
        (self.bucket/row["archive_receipt"]["object"]["key"]).write_bytes(b"corrupt")
        dest=self.root/"restored"
        with self.assertRaisesRegex(ValueError,"read-back receipt"):
            recovery.restore(self.index,digest,self.q4,dest,objects=self.bucket)
        self.assertFalse(dest.exists())
        self.assertFalse(list(self.root.glob('.q5-recovery-*')))

    def test_no_replace_when_existing_empty_directory_appears_at_publication(self):
        source_dir=self.root/"staged"
        source_dir.mkdir()
        (source_dir/"ok").write_text("yes")
        dest=self.root/"conflict"
        dest.mkdir()
        with self.assertRaises(FileExistsError):
            recovery.rename_new_directory(source_dir,dest)
        self.assertTrue((source_dir/"ok").is_file())
        self.assertEqual(list(dest.iterdir()),[])

    def test_injected_child_span_cannot_claim_descendance(self):
        sh=self.shards[0]
        original=self.q5/"shard-000.sqlite"
        original.unlink()
        group=source.Group(0,sh.first_row,sh.rows)
        with manifest.ShardManifest(self.q5,sh,self.ids[-1]) as db:
            db.write_group(group,[manifest.Entry.from_text(sh.first_row,2,3,"日本語")],visited_rows=2)
            new=db.summary(frame={0})
        prov=self.q5/"provenance/000.json"
        write(prov,{"base":recovery.read(prov)["base"],"refined":new})
        # Regenerate a read-back receipt deliberately paired with the wrong subset.
        (self.q5/"r2-archive"/self.ids[-1]/"shard-000.sqlite.receipt.json").unlink()
        with patch.object(archive_checkpoint.subprocess,"run",side_effect=self.transport):
            archive_candidate.archive_completed(self.q5,limit=1,wrangler="test")
        with self.assertRaisesRegex(ValueError,"contains entries"):
            self.build()
        self.assertFalse(self.index.exists())
