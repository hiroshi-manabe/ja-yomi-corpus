"""Index previously read-back Q5 shard objects and restore a completed prefix beside a confirmed Q4."""
import argparse
import ctypes
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile

import archive_checkpoint
import archive_release
import collect_precision
import selection_manifest as manifest
import source_snapshot as source


FORMAT = "ja-yomi-private-precision-recovery-v1"
GUARDED = {"policy_sha256": "0ba57edd3cd41e23d5c22c6afd62268532e8c952ed8ded0c1aa961cca3343d81",
           "inventory_sha256": "d77e2321b0a6b221a5d7256531ed5e58d748987aea57fd836b8a8c93e2ab75ca",
           "sentences": 4665040}
POLISHED = {"policy_sha256": "0d611c12eb4a380c646fee01ee07a08bcd7b572a8ebda8324e206e27d518195d",
            "inventory_sha256": "5a5f01e9f449232276c1ef7ec31056fc9b6280714f6b5ff59d2a18409b14efbe",
            "sentences": 3497082}
PRECISION = "b65df807d14dd4d41db997a87cb410fc665e5edb2c5a5a7193391e0f76e654d6"
POLICY_OBJECT_SHA = "4864d7c0e7da2382d8b3d1bd11c1ed99b916fbd6fcc31837fbe2189016a8d9cf"
POLICY_BYTES = 3578


def read(path):
    return json.loads(path.read_bytes())


def fingerprint(value):
    return hashlib.sha256(manifest.canonical(value)).hexdigest()


def same(left, right):
    return manifest.canonical(left) == manifest.canonical(right)


def polished(directory):
    settings = read(directory/"policy.json")
    ancestor = read(directory/"base-policy.json")
    if fingerprint(settings) != POLISHED["policy_sha256"] or fingerprint(ancestor) != GUARDED["policy_sha256"]:
        raise ValueError("Supply the original polished selection and its registered parent policy")
    inventory = manifest._inventory(directory, POLISHED["policy_sha256"], False)
    if (fingerprint(inventory) != POLISHED["inventory_sha256"] or inventory["sentences"] != POLISHED["sentences"]
            or settings["base_policy"] != GUARDED["policy_sha256"]):
        raise ValueError("Complete Q4 inventory differs from its registered identity")
    parents = []
    for child in inventory["shards"]:
        receipt = read(directory/"provenance"/f"{child['number']:03d}.json")
        parent = receipt.get("base", {})
        if (set(receipt) != {"base","refined"} or not same(receipt["refined"],child)
                or not valid_child(child, parent, child_is_smaller=False)):
            raise ValueError("Q4 provenance differs from its complete inventory or original frame")
        parents.append(parent)
    ancestor_inventory = {**inventory, "shards":parents, "sentences":sum(p["sentences"] for p in parents),
                          "policy_sha256":GUARDED["policy_sha256"]}
    if fingerprint(ancestor_inventory) != GUARDED["inventory_sha256"] or ancestor_inventory["sentences"] != GUARDED["sentences"]:
        raise ValueError("Aggregate parent receipts do not reconstruct the confirmed Q2 inventory")
    expected = {"state":"candidate", "policy_sha256":POLISHED["policy_sha256"], "base_policy":GUARDED["policy_sha256"],
                "base_inventory_sha256":GUARDED["inventory_sha256"], "inventory_sha256":POLISHED["inventory_sha256"],
                "base_sentences":GUARDED["sentences"], "sentences":POLISHED["sentences"], "shards":len(parents)}
    if not same(read(directory/"refinement.json"), expected):
        raise ValueError("Incomplete or inconsistent Q4 refinement")
    return settings, inventory


def valid_child(parent, summary, *, child_is_smaller=True):
    if not isinstance(summary,dict) or set(summary) != set(parent):
        return False
    count, digest = summary["sentences"], summary["logical_sha256"]
    if type(count) is not int or count < 0 or not isinstance(digest,str) or not re.fullmatch(archive_release.HEX,digest):
        return False
    if (count > parent["sentences"] if child_is_smaller else count < parent["sentences"]):
        return False
    return same(summary, {**parent, "sentences":count, "logical_sha256":digest})


def checked_object(receipt, summary=None):
    identity = {"policy_sha256": PRECISION}
    prefix = f"candidates/{PRECISION}"
    filename = "policy.json"
    if summary is None:
        prefix += "/policy"
    else:
        number = summary["number"]
        identity.update(shard=number, logical_sha256=summary["logical_sha256"])
        prefix += f"/shard-{number:03d}/{summary['logical_sha256']}"
        filename = f"shard-{number:03d}.sqlite"
    if set(receipt) != {"identity","object"} or not same(receipt["identity"],identity):
        raise ValueError("Candidate object receipt identity differs")
    obj = archive_release._receipt(receipt["object"],prefix,filename)
    if summary is None and (obj["sha256"],obj["bytes"]) != (POLICY_OBJECT_SHA,POLICY_BYTES):
        raise ValueError("Unexpected precision policy object")
    return obj


def check_index(index, inventory):
    prefix = index.get("prefix")
    if type(prefix) is not int or not 1 <= prefix <= len(inventory["shards"]):
        raise ValueError("Specify a positive completed prefix within the source catalog")
    fixed = {"format":FORMAT, "source":source.REVISION, "catalog_sha256":inventory["source_catalog_sha256"],
             "guarded":GUARDED, "polished":POLISHED, "precision_policy_sha256":PRECISION, "prefix":prefix}
    if (set(index) != set(fixed)|{"policy_receipt","shards"} or not same({k:index[k] for k in fixed},fixed)
            or not isinstance(index["shards"],list) or prefix != len(index["shards"])):
        raise ValueError("Recovery index has unexpected members or lineage")
    checked_object(index["policy_receipt"])
    for n, item in enumerate(index["shards"]):
        provenance = item.get("provenance", {})
        parent = inventory["shards"][n]
        if (set(item) != {"archive_receipt","provenance"} or set(provenance) != {"base","refined"}
                or not same(provenance["base"],parent) or not valid_child(parent,provenance["refined"])):
            raise ValueError("Prefix provenance is not ordered or differs from its supplied Q4")
        checked_object(item["archive_receipt"],provenance["refined"])


def selected_subset(parent, child):
    for left, right in zip(parent.blocks(with_disposition=True), child.blocks(with_disposition=True), strict=True):
        if left[0] != right[0] or left[3] != right[3] or not set(right[1]).issubset(left[1]):
            raise ValueError("Q5 contains entries or a group different from the supplied Q4")


def check_database(q4, q5, shard, settings, expected, *, normalized=False):
    with (manifest.ShardManifest(q4,shard,POLISHED["policy_sha256"],readonly=True) as parent,
          manifest.ShardManifest(q5,shard,PRECISION,readonly=True) as child):
        if normalized:
            schema = set(child.db.execute("SELECT type,name FROM sqlite_schema"))
            if (schema != {("table","groups"),("table","metadata")}
                    or list(child.db.execute("SELECT id,header FROM metadata")) != [(1,child.header)]):
                raise ValueError("Remote child is not a normalized candidate checkpoint")
        if not same(child.summary(frame=manifest.expected_frame(settings,shard)),expected):
            raise ValueError("Precision shard content differs from provenance")
        selected_subset(parent,child)


def build(q5, q4, prefix, output):
    _, inventory = polished(q4)
    settings = read(q5/"policy.json")
    if (fingerprint(settings) != PRECISION or fingerprint(read(q5/"base-policy.json")) != POLISHED["policy_sha256"]
            or settings["base_policy"] != POLISHED["policy_sha256"]):
        raise ValueError("Unexpected Q5 policy chain")
    if type(prefix) is not int or not 1 <= prefix <= len(inventory["shards"]):
        raise ValueError("Specify an explicit positive completed prefix")
    receipts = q5/"r2-archive"/PRECISION
    index = {"format":FORMAT, "source":source.REVISION, "catalog_sha256":inventory["source_catalog_sha256"],
             "guarded":GUARDED, "polished":POLISHED, "precision_policy_sha256":PRECISION, "prefix":prefix,
             "policy_receipt":read(receipts/"policy.json.receipt.json"), "shards":[]}
    for shard in source.shards()[:prefix]:
        n = shard.number
        item = {"archive_receipt":read(receipts/f"shard-{n:03d}.sqlite.receipt.json"),
                "provenance":read(q5/"provenance"/f"{n:03d}.json")}
        index["shards"].append(item)
    check_index(index,inventory)
    for shard, item in zip(source.shards()[:prefix],index["shards"],strict=True):
        check_database(q4,q5,shard,settings,item["provenance"]["refined"])
    manifest._publish(output,manifest.canonical(index)+b"\n")
    return info(index,"indexed_existing_readback_receipts")


def info(index, state):
    return {"state":state,"index_bytes_sha256":hashlib.sha256(manifest.canonical(index)+b"\n").hexdigest(),
            "complete_q5_prefix":index["prefix"],
            "q5_sentences":sum(row["provenance"]["refined"]["sentences"] for row in index["shards"]),
            "q4_inventory_sha256":POLISHED["inventory_sha256"], "precision_policy_sha256":PRECISION}


def verified_index(path, expected, q4):
    data = path.read_bytes()
    if not isinstance(expected,str) or not re.fullmatch(archive_release.HEX,expected) or hashlib.sha256(data).hexdigest() != expected:
        raise ValueError("Recovery index byte digest does not match the supplied commitment")
    index = json.loads(data)
    if data != manifest.canonical(index)+b"\n":
        raise ValueError("Expected the canonical private recovery index")
    parent_settings, inventory = polished(q4)
    check_index(index, inventory)
    return index,parent_settings


def fetch(obj, path, objects, wrangler):
    if objects is None:
        archive_release._get(obj["key"],path,obj["sha256"],obj["bytes"],wrangler)
    else:
        shutil.copyfile(objects/obj["key"],path)
        if path.stat().st_size != obj["bytes"] or archive_checkpoint.checksum(path) != obj["sha256"]:
            raise ValueError("Local copy of the private bucket object differs from its read-back receipt")


def rename_new_directory(directory, destination):
    # POSIX rename() may replace an empty directory created during a long restore.
    if sys.platform == "darwin":
        result = ctypes.CDLL(None,use_errno=True).renamex_np(os.fsencode(directory),os.fsencode(destination),4)
    elif sys.platform.startswith("linux"):
        result = ctypes.CDLL(None,use_errno=True).renameat2(-100,os.fsencode(directory),-100,os.fsencode(destination),1)
    elif os.name == "nt":
        os.rename(directory,destination)
        return
    else:
        raise OSError("Atomic no-replace directory publication requires macOS, Linux or Windows")
    if result:
        error = ctypes.get_errno()
        raise OSError(error,os.strerror(error),destination)


def restore(path, expected, q4, destination, *, objects=None, wrangler=None):
    if os.path.lexists(destination):
        raise FileExistsError(destination)
    if destination.resolve().is_relative_to(q4.resolve()):
        raise ValueError("Restore into a new directory separate from the supplied Q4")
    index,parent_settings = verified_index(path,expected,q4)
    destination.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".q5-recovery-",dir=destination.parent) as temp:
        target = Path(temp)/"candidates"
        receipts = target/"r2-archive"/PRECISION
        receipts.mkdir(parents=True)
        (target/"provenance").mkdir()
        (target/"base-policy.json").write_bytes(manifest.canonical(parent_settings)+b"\n")
        policy_path = target/"policy.json"
        fetch(checked_object(index["policy_receipt"]),policy_path,objects,wrangler)
        settings = read(policy_path)
        if (fingerprint(settings) != PRECISION or settings.get("base_policy") != POLISHED["policy_sha256"]
                or policy_path.read_bytes() != manifest.canonical(settings)+b"\n"):
            raise ValueError("Recovered policy is not the registered precision policy")
        (receipts/"policy.json.receipt.json").write_bytes(manifest.canonical(index["policy_receipt"])+b"\n")
        for shard,item in zip(source.shards()[:index["prefix"]],index["shards"],strict=True):
            filename = f"shard-{shard.number:03d}.sqlite"
            provenance, receipt = item["provenance"], item["archive_receipt"]
            fetch(checked_object(receipt,provenance["refined"]),target/filename,objects,wrangler)
            check_database(q4,target,shard,settings,provenance["refined"],normalized=True)
            (target/"provenance"/f"{shard.number:03d}.json").write_bytes(manifest.canonical(provenance)+b"\n")
            (receipts/(filename+".receipt.json")).write_bytes(manifest.canonical(receipt)+b"\n")
            # Native completion checks run before it opens the original source or initializes a model.
            if not same(collect_precision.collect_shard(q4,target,settings,PRECISION,shard),provenance):
                raise ValueError("Recovered archive cannot satisfy the native precision collector")
        rename_new_directory(target,destination)
    return info(index,"restored_checked_native_completed_shards")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="mode",required=True)
    b = sub.add_parser("build")
    b.add_argument("--q5",required=True,type=Path)
    b.add_argument("--prefix",required=True,type=int,help="Number of complete contiguous shards from zero")
    b.add_argument("--output",required=True,type=Path)
    v = sub.add_parser("verify",help="Verify the committed index against local Q4 without fetching any objects")
    r = sub.add_parser("restore")
    for action in (b,v,r):
        action.add_argument("--q4",required=True,type=Path)
    for action in (v,r):
        action.add_argument("index",type=Path)
        action.add_argument("--expect-sha256",required=True,help="SHA-256 of the exact index file including newline")
    r.add_argument("--destination",required=True,type=Path,help="New Q5 candidates directory for the native collector")
    sources = r.add_mutually_exclusive_group()
    sources.add_argument("--objects",type=Path,help="Local private bucket mirror, rooted immediately above candidates/")
    sources.add_argument("--wrangler",help="Optional Wrangler executable for fetching the private R2 objects")
    args = parser.parse_args()
    if args.mode == "build":
        result = build(args.q5,args.q4,args.prefix,args.output)
    elif args.mode == "verify":
        index,_ = verified_index(args.index,args.expect_sha256,args.q4)
        result = info(index,"verified_index_and_local_q4_without_object_fetch")
    else:
        result = restore(args.index,args.expect_sha256,args.q4,args.destination,objects=args.objects,wrangler=args.wrangler)
    print(json.dumps(result,sort_keys=True))
