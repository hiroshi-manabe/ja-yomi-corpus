"""Recheck a fixed tutoring template using selected-span digests, then pinned source text."""
import argparse
import csv
import hashlib
import io
import json
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

import audit_final_selection as audit
import precision_policy
import locality_mask as mask
from precision_preflight import PRECISION
from projected_parquet import ProjectedShardReader
import selection_manifest as manifest
import source_snapshot as source
import tutoring_reuse as reuse
from passage_methods import source_fragments


POSTAL_ZIP_SHA256 = "db92fcf624bb7280e6f51900aebe03adeafbd168796e59412dbc22a80abb85b9"
POSTAL_CSV_SHA256 = "33a3a1e14a69778282cfb22c17ba0b5f888669d091ada93e1ba960f259f6b2d5"
SEED_SHARDS = 9


def town_labels(path):
    payload = path.read_bytes()
    if hashlib.sha256(payload).hexdigest() != POSTAL_ZIP_SHA256:
        raise ValueError("Postal archive differs from the checked release")
    with zipfile.ZipFile(io.BytesIO(payload)) as archive:
        member, = archive.namelist()
        data = archive.read(member)
    if hashlib.sha256(data).hexdigest() != POSTAL_CSV_SHA256:
        raise ValueError("Postal member differs from the checked release")
    labels = set()
    for row in csv.reader(io.StringIO(data.decode("utf-8-sig"))):
        labels.update((row[7], row[8], row[8].partition("（")[0]))
    labels.discard("")
    if len(labels) != 89746:
        raise ValueError("The normalized postal label count has changed")
    return labels


def scan(directory, settings, shards, needles, *, include_reserved):
    sites = defaultdict(list)
    totals = Counter()
    receipts = []
    for shard in shards:
        receipt = json.loads((directory / "provenance" / f"{shard.number:03d}.json").read_bytes())["refined"]
        frame = manifest.expected_frame(settings, shard)
        reserved = audit.frame_group(shard, settings, final=True)[0]
        counts = Counter()
        with manifest.ShardManifest(directory, shard, PRECISION, readonly=True) as db:
            if include_reserved:
                # A single ordered decode checks the original q5 receipt and shortlists spans.
                logical = hashlib.sha256(db.header)
                seen = 0
                for group, entries, raw_digest, status in db.blocks(with_disposition=True):
                    if group.number != seen or ((group.number in frame) != (status == "assessed")):
                        raise ValueError("Unexpected shard geometry")
                    logical.update(manifest.canonical([group.number,group.first_row,group.rows,status,
                                                       len(entries),raw_digest.hex()]) + b"\n")
                    seen += 1
                    if status == "assessed":
                        counts["groups"] += 1
                        counts["occurrences"] += len(entries)
                        for entry in entries:
                            if entry.digest in needles:
                                sites[shard.number,group.number,entry.row].append(entry)
                if (seen != shard.groups or logical.hexdigest() != receipt["logical_sha256"]
                        or counts["occurrences"] != receipt["sentences"] or counts["groups"] != receipt["assessed_groups"]):
                    raise ValueError("A completed output no longer matches its shard receipt")
            else:
                for number in sorted(frame - {reserved}):
                    _, entries = audit.block(db, number)
                    counts["groups"] += 1
                    counts["occurrences"] += len(entries)
                    for entry in entries:
                        if entry.digest in needles:
                            sites[shard.number,number,entry.row].append(entry)
        totals.update(counts)
        receipts.append({"number":shard.number,"logical_sha256":receipt["logical_sha256"],
                         "scanned_occurrences":counts["occurrences"]})
    return sites, totals, receipts


def checked(rows, parent):
    by_shard = defaultdict(lambda: defaultdict(set))
    for number, group, row in rows:
        by_shard[number][group].add(row)
    privacy = precision_policy.PrecisionPolicy(None)
    for number, groups in sorted(by_shard.items()):
        with ProjectedShardReader(source.shards()[number]) as reader:
            for g, wanted in sorted(groups.items()):
                seen = set()
                for row, record in reader.rows(g, columns=("text", "url")):
                    if row not in wanted:
                        continue
                    seen.add(row)
                    key = (number,g,row)
                    text = record["text"]
                    if (audit.allowed_source(text, parent) and not privacy.privacy_hold(text)
                            and not audit.evidence(record)[1]):
                        for entry in rows[key]:
                            try:
                                entry.recover(text)
                            except ValueError:
                                raise ValueError("Source and inventory differ") from None
                        yield key, record
                if seen != wanted:
                    raise ValueError("Pinned source did not return every shortlisted document")


def build_index(q5, settings, parent, postal):
    rules = reuse.load_registry()
    anchor = bytes.fromhex(rules["anchor_blake2b128"])
    hits, _, _ = scan(q5, settings, source.shards()[:SEED_SHARDS], {anchor}, include_reserved=False)
    schemas = set()
    for _, record in checked(hits, parent):
        pointed = reuse.locate(record, rules)
        if pointed:
            place, intro = pointed
            schemas.add(intro.replace(place, reuse.PLACEHOLDER))
    if len(schemas) != 1:
        raise ValueError("Could not reconstruct the unique signed introduction")
    prefix, = schemas
    names = reuse.registered_places()
    if postal is not None and town_labels(postal) != names:
        raise ValueError("Postal archive and registered label file differ")
    surfaces = {manifest.text_digest(p.text.replace(reuse.PLACEHOLDER, loc))
                for p in source_fragments(prefix) for loc in names}
    surfaces.update(bytes.fromhex(row["surface_digest"]) for row in rules["later_confirmed"].values())
    return b"".join(sorted(surfaces))


def run(state, postal, count, include_reserved, index):
    shards = source.shards()
    if not 1 <= count <= len(shards) or (include_reserved and count != len(shards)):
        raise ValueError("Use all completed shards for the final inventory")
    q5 = state / "candidate-05-precision/candidates"
    q4 = state / "candidate-04-polished/candidates"
    settings, policy = audit.policy(q5)
    parent, upstream = audit.policy(q4)
    if (policy != PRECISION or upstream != precision_policy.PARENT
            or settings["rules_sha256"] != precision_policy.rule_hashes()):
        raise ValueError("Unexpected precision input policies or source checks")
    if include_reserved:
        final = json.loads((q5 / "refinement.json").read_bytes())
        if (final["policy_sha256"] != policy or final["shards"] != len(shards)):
            raise ValueError("A complete precision refinement is required")
    rules = reuse.load_registry()
    if index.exists():
        data = index.read_bytes()
    else:
        data = build_index(q5, settings, parent, postal)
    if len(data) != 448734 * 16 or hashlib.sha256(data).hexdigest() != mask.INDEX_SHA:
        raise ValueError("Wrong registered surface index")
    if not index.exists():
        manifest._publish(index, data)
    surfaces = {data[n:n+16] for n in range(0,len(data),16)}
    hits, scanned, summaries = scan(q5, settings, shards[:count], surfaces, include_reserved=include_reserved)
    statuses = Counter({"public_shortlist_documents":0, **dict.fromkeys(mask.KINDS,0)})
    ledger = defaultdict(list)
    for key, record in checked(hits, parent):
        statuses["public_shortlist_documents"] += 1
        match = reuse.matched_spans(record, rules)
        for entry in hits[key]:
            verdict = match.get((entry.start, entry.end))
            if verdict:
                place, _ = reuse.locate(record, rules)
                statuses[verdict] += 1
                ledger[key[0]].append([key[0], key[1], entry.row, entry.start, entry.end, entry.digest.hex(),
                                       reuse.signature(record["text"]), reuse.signature(place), verdict])
    for s in summaries:
        shard_rows = ledger[s["number"]]
        shard_rows.sort()
        category = Counter(r[-1] for r in shard_rows)
        s.update({k:category[k] for k in mask.KINDS},
                 matched_occurrences=len(shard_rows),entries_sha256=mask.digest(shard_rows))
    roots = [s["logical_sha256"] for s in summaries]
    proof = {"format": mask.FORMAT, "source": source.REVISION, "policy": policy, "shards": count,
             "inventory_sha256": final["inventory_sha256"] if include_reserved else mask.digest(roots),
             "includes_reserved_groups": include_reserved, "postal_zip_sha256": POSTAL_ZIP_SHA256,
             "registry_sha256": hashlib.sha256(reuse.REGISTRY.read_bytes()).hexdigest(),
             "surface_index_sha256": mask.INDEX_SHA, "implementation_sha256": mask.software(),
             "scanned":scanned["occurrences"],"scanned_groups":scanned["groups"], "shortlist_documents": len(hits),
             "shortlist_occurrences": sum(map(len,hits.values())), "verified": dict(statuses),
             "matched_occurrences": sum(s["matched_occurrences"] for s in summaries),
             "shard_receipt_root": mask.digest(roots), "shard_summaries": summaries,
             "entries_sha256": mask.digest([s["entries_sha256"] for s in summaries])}
    mask._public(proof, include_reserved)
    return proof, ledger


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("state", type=Path)
    parser.add_argument("postal_zip", type=Path, nargs="?", help="Optional pinned Japan Post archive for rebuilding the index")
    parser.add_argument("--index",type=Path,help="Private signed index containing only surface digests")
    parser.add_argument("--shards", type=int, default=SEED_SHARDS)
    parser.add_argument("--include-reserved", action="store_true")
    parser.add_argument("--directory", type=Path, help="Private immutable ledger directory")
    args = parser.parse_args()
    index = args.index or (args.state / "diagnostics/tutoring-reuse/registered-surfaces.bin")
    index.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    proof, ledger = run(args.state, args.postal_zip, args.shards, args.include_reserved, index)
    if args.directory:
        directory = args.directory
        directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        for summary in proof["shard_summaries"]:
            number = summary["number"]
            manifest._publish(directory / f"{number:03d}.json", manifest.canonical(ledger[number]) + b"\n")
            with mask.open_shard(directory, number, proof=proof):
                pass
        manifest._publish(directory / "proof.json", manifest.canonical(proof) + b"\n")
    print(json.dumps({k:v for k,v in proof.items() if k!="shard_summaries"}, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
