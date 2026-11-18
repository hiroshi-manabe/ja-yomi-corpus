"""Checked, occurrence-only private ledger for a single verified tutoring campaign."""
import hashlib
import json
import re
from collections import Counter, defaultdict
from contextlib import nullcontext
from pathlib import Path

import selection_manifest as manifest
import source_snapshot as source
import tutoring_reuse as reuse
from precision_preflight import PRECISION


FORMAT = "ja-yomi-verified-tutoring-occurrences-v1"
ZIP_SHA = "db92fcf624bb7280e6f51900aebe03adeafbd168796e59412dbc22a80abb85b9"
INDEX_SHA = "2ffdf5e0aa2e74153bc609db7bacd68479fad507f8882552a1a5badeb487434e"
REGISTRY_SHA = "d55dd675aa149d540bc88eb9996094fe3a7b0798c58ff40b0b444a3af6eedde9"
KINDS = ("localized_introduction", "repeated_later_promotion")
PUBLIC_KEYS = {"format","source","policy","shards","inventory_sha256","registry_sha256","postal_zip_sha256",
               "surface_index_sha256","implementation_sha256","shard_receipt_root","scanned","scanned_groups",
               "shortlist_documents","shortlist_occurrences","verified","matched_occurrences","entries_sha256",
               "shard_summaries","includes_reserved_groups"}
SHARD_KEYS = {"number","logical_sha256","scanned_occurrences","matched_occurrences","entries_sha256",*KINDS}


def digest(value):
    return hashlib.sha256(manifest.canonical(value)).hexdigest()


def software():
    here = Path(__file__).resolve().parent
    return digest({name: hashlib.sha256((here / name).read_bytes()).hexdigest()
                   for name in ("locality_mask.py", "tutoring_reuse.py", "audit_tutoring_inventory.py")})


def _check(test):
    if not test:
        raise ValueError("Invalid locality evidence or source binding")


def _uint(n):
    return type(n) is int and n >= 0


def _sha(s):
    return isinstance(s,str) and re.fullmatch("[0-9a-f]{64}",s) is not None


def _public(proof, final):
    _check(isinstance(proof,dict) and set(proof) == PUBLIC_KEYS)
    _check(proof["format"] == FORMAT and proof["source"] == source.REVISION and proof["policy"] == PRECISION)
    _check(proof["registry_sha256"] == REGISTRY_SHA == hashlib.sha256(reuse.REGISTRY.read_bytes()).hexdigest())
    _check(proof["postal_zip_sha256"] == ZIP_SHA and proof["surface_index_sha256"] == INDEX_SHA
           and proof["implementation_sha256"] == software())
    _check(proof["includes_reserved_groups"] is final)
    sh = proof["shard_summaries"]
    _check(isinstance(sh,list) and _uint(proof["shards"]) and 0 < len(sh) == proof["shards"] <= len(source.shards()))
    _check((not final or len(sh) == len(source.shards())) and _sha(proof["inventory_sha256"]))
    for n, item in enumerate(sh):
        _check(isinstance(item,dict) and set(item) == SHARD_KEYS and _uint(item["number"]) and item["number"] == n)
        _check(_sha(item["logical_sha256"]) and _sha(item["entries_sha256"]))
        _check(all(_uint(item[k]) for k in ("scanned_occurrences","matched_occurrences",*KINDS)))
        _check(sum(item[k] for k in KINDS) == item["matched_occurrences"] <= item["scanned_occurrences"])
        if not item["matched_occurrences"]:
            _check(item["entries_sha256"] == digest([]))
    verified = proof["verified"]
    _check(isinstance(verified,dict) and set(verified) == {"public_shortlist_documents",*KINDS})
    _check(all(_uint(n) for n in verified.values()))
    _check(all(_uint(proof[k]) for k in ("scanned","scanned_groups","shortlist_documents","shortlist_occurrences","matched_occurrences")))
    _check(sum(i["scanned_occurrences"] for i in sh) == proof["scanned"])
    _check(proof["matched_occurrences"] == sum(i["matched_occurrences"] for i in sh))
    for k in KINDS:
        _check(verified[k] == sum(i[k] for i in sh))
    _check(verified["public_shortlist_documents"] <= proof["shortlist_documents"] <= proof["shortlist_occurrences"]
           <= proof["scanned"] and proof["matched_occurrences"] <= proof["shortlist_occurrences"])
    _check(proof["shard_receipt_root"] == digest([i["logical_sha256"] for i in sh]))
    _check(proof["entries_sha256"] == digest([i["entries_sha256"] for i in sh]))
    return proof


def validate_public(proof):
    return _public(proof, True)


def verify(directory, base, q5_policy_sha, base_inventory):
    proof = validate_public(json.loads((Path(directory)/"proof.json").read_bytes()))
    _check(q5_policy_sha == proof["policy"] == base_inventory["policy_sha256"])
    _check(digest(base_inventory) == proof["inventory_sha256"] and base_inventory["sentences"] == proof["scanned"]
           and base_inventory["assessed_groups"] == proof["scanned_groups"])
    refinement = json.loads((Path(base)/"refinement.json").read_bytes())
    _check(refinement["inventory_sha256"] == proof["inventory_sha256"] and refinement["policy_sha256"] == q5_policy_sha)
    for actual, item in zip(base_inventory["shards"], proof["shard_summaries"], strict=True):
        _check(actual["number"] == item["number"] and actual["logical_sha256"] == item["logical_sha256"]
               and actual["sentences"] == item["scanned_occurrences"])
        with open_shard(directory, item["number"], proof=proof):
            pass
    return proof


class _Shard:
    def __init__(self, receipt, rows):
        self.receipt = receipt
        self._groups = defaultdict(dict)
        _check(isinstance(rows,list) and len(rows) == receipt["matched_occurrences"] and digest(rows) == receipt["entries_sha256"])
        counts = Counter()
        last = None
        for item in rows:
            _check(isinstance(item,list) and len(item) == 9)
            n,g,row,start,end,surface,page,place,kind = item
            _check(all(_uint(i) for i in (n,g,row,start,end)) and n == receipt["number"] and start < end)
            _check(isinstance(surface,str) and re.fullmatch("[0-9a-f]{32}",surface) and _sha(page) and _sha(place) and kind in KINDS)
            key = (g,row,start,end)
            _check(last is None or last < key)
            last = key
            self._groups[g][(row,start,end,bytes.fromhex(surface))] = kind
            counts[kind] += 1
        _check(all(counts[k] == receipt[k] for k in KINDS))

    def nonempty_groups(self):
        return tuple(self._groups)

    def for_group(self, group_number, original_q5_entries):
        _check(_uint(group_number))
        wanted = self._groups.get(group_number, {})
        indices = frozenset(i for i,e in enumerate(original_q5_entries)
                            if (e.row,e.start,e.end,e.digest) in wanted)
        _check(len(indices) == len(wanted))
        return indices


def open_shard(directory, shard_number, *, proof=None):
    _check(_uint(shard_number))
    path = Path(directory)
    if proof is None:
        proof = validate_public(json.loads((path/"proof.json").read_bytes()))
    _check(shard_number < len(proof["shard_summaries"]))
    summary = proof["shard_summaries"][shard_number]
    rows = json.loads((path/f"{shard_number:03d}.json").read_bytes())
    return nullcontext(_Shard(summary, rows))
