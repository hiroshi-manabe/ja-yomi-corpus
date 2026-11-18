"""Assemble a candidate with bounded verbatim repetition and vetted FineWeb2 supplements."""

import argparse
import hashlib
import itertools
import json
import sqlite3
import struct
import tempfile
from collections import defaultdict
from contextlib import ExitStack, closing
from pathlib import Path

import selection_manifest as manifest
import source_snapshot as source


PACK = struct.Struct('>16sQQQ')
SEED = 2026111947


def _coordinate(entry):
    return (entry.row, entry.start, entry.end)


def _combine(entries, extra):
    """Merge two ordered, nonoverlapping selections; shared positions must agree."""
    if not extra:
        return entries
    merged = {}
    for e in itertools.chain(entries, extra):
        if merged.setdefault(_coordinate(e), e) != e:
            raise ValueError('Conflicting digests at a supplement coordinate')
    return [merged[c] for c in sorted(merged)]


def load_supplements(paths):
    """Union independently approved sets and keep a fingerprint of every input."""
    paths = [paths] if isinstance(paths, Path) else list(paths)
    if not paths:
        raise ValueError("No supplement files supplied")
    inputs = [json.loads(path.read_bytes()) for path in paths]
    if len(inputs) == 1:
        return inputs[0]
    revision = inputs[0]["revision"]
    rules = inputs[0].get("whole_source_review_rules")
    unique = {}
    for evidence in inputs:
        if evidence["revision"] != revision or evidence.get("whole_source_review_rules") != rules:
            raise ValueError("Supplement sets have different source or review rules")
        for item in evidence["entries"]:
            key = (item["row"], item["start"], item["end"])
            if unique.setdefault(key, item) != item:
                raise ValueError("Conflicting evidence for the same supplemental span")
    merged = {"revision":revision, "entries":[unique[k] for k in sorted(unique)],
              "input_sha256":sorted({hashlib.sha256(manifest.canonical(v)).hexdigest() for v in inputs})}
    if rules is not None:
        merged["whole_source_review_rules"] = rules
    return merged


def _resolve_supplements(path, base, policy, *, model_directory=None):
    """Replay approved additions and ensure every source row in each extra group is accounted for."""
    if path is None:
        return {}, {}
    from passage_methods import source_fragments
    from privacy_context import withheld_fragment_indices
    base_settings = json.loads((base / 'policy.json').read_bytes())
    precision = None
    if base_settings.get("method") == "precision_refinement":
        import precision_policy
        precision = precision_policy.load(base_settings,model_directory=model_directory)
    qualified = 'source_qualification_sha256' in base_settings
    if qualified:
        import source_qualification
        digest = hashlib.sha256(Path(source_qualification.__file__).read_bytes()).hexdigest()
        if base_settings['source_qualification_sha256'] != digest:
            raise ValueError('Qualified source policy must be replayed at its original revision')
    polished = 'final_checks' in base_settings
    if polished:
        import refine_selection
        import surface_polish
        if base_settings['final_checks'] != refine_selection.final_recipe():
            raise ValueError('Supplement checks differ from the polished selection')
    evidence = load_supplements(path)
    if evidence.get('revision') != source.REVISION:
        raise ValueError('Supplement source revision differs from the selection')
    by_row = defaultdict(list)
    whole_page_reviewed = {}
    if qualified:
        expected = {"qualification_sha256":base_settings["source_qualification_sha256"],
                    "privacy_sha256":base_settings["privacy_context_sha256"]}
        rules = evidence.get("whole_source_review_rules", {})
        if not all(rules.get(k) == v for k,v in expected.items()):
            raise ValueError("Supplement review version differs from qualified selection")
    for item in evidence['entries']:
        if not str(item.get('reason', '')).strip():
            raise ValueError('Each addition needs a reviewed coverage reason')
        entry = manifest.Entry(item['row'], item['start'], item['end'], bytes.fromhex(item['digest']))
        if len(entry.digest) != 16 or not (0 <= entry.row < source.POPULATION and 0 <= entry.start < entry.end):
            raise ValueError('Invalid supplemental span')
        by_row[entry.row].append(entry)
        if item.get('whole_source_review') == 'accepted':
            whole_page_reviewed[entry] = item
    if not by_row:
        raise ValueError('The supplement file contains no entries')
    located = defaultdict(list)
    for shard in source.shards():
        wanted = sorted(r for r in by_row if shard.first_row <= r < shard.first_row + shard.rows)
        if not wanted:
            continue
        with source.open_shard(shard, read_ahead=0) as reader, manifest.ShardManifest(base, shard, policy, readonly=True) as original:
            for n, rows in itertools.groupby(wanted, lambda r: reader.group_for_row(r).number):
                group = reader.groups[n]
                check = set(rows)
                recorded = original.db.execute('SELECT first_row,rows FROM groups WHERE group_id=?', (n,)).fetchone()
                if recorded != (group.first_row, group.rows):
                    raise ValueError('Supplement group disagrees with source geometry')
                visited = 0
                columns = ('text', 'url') if qualified else ('text',)
                for row, record in reader.rows(n, columns=columns):
                    if row != group.first_row + visited:
                        raise ValueError('Supplement group has a missing or unordered row')
                    visited += 1
                    if row not in check:
                        continue
                    text = record['text']
                    parts = list(source_fragments(text))
                    withheld = withheld_fragment_indices(text, parts)
                    if qualified:
                        import register_audit
                        from urllib.parse import urlsplit
                        if withheld:
                            raise ValueError('A whole-source-reviewed page contains withheld material')
                        host = register_audit.name_of_site(urlsplit(record['url']).hostname)
                        host_digest = hashlib.sha256(host.encode("utf-8")).hexdigest()
                        automatic = source_qualification.qualifies_source(text)
                        whole_digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
                        for entry in by_row[row]:
                            review = whole_page_reviewed.get(entry, {})
                            if (review.get("whole_source_sha256") != whole_digest or
                                    review.get("automatic_source_qualified") is not automatic or
                                    review.get("source_site_sha256") != host_digest or
                                    not str(review.get("whole_source_purpose", "")).strip()):
                                raise ValueError('Supplement needs a verified whole-source review')
                    if polished:
                        if refine_selection.final_source_hold(text):
                            raise ValueError('A supplemental source failed a final source check')
                        if refine_selection.reviewed_campaign(record['url'], parts, withheld):
                            raise ValueError('A supplemental source matches a reviewed campaign')
                        reasons = surface_polish.reasons(text, parts, withheld)
                        withheld = set(withheld) | {i for i, hits in reasons.items()
                                                   if hits & surface_polish.SELECTED_REASONS}
                    if precision is not None and precision.choose(record,by_row[row]) != by_row[row]:
                        raise ValueError('A supplemental occurrence failed a final precision check')
                    available = {(p.start,p.end) for i,p in enumerate(parts) if i not in withheld}
                    for e in by_row[row]:
                        if (e.start,e.end) not in available:
                            raise ValueError('A reviewed addition failed the current privacy or boundary screen')
                        e.recover(text)
                        located[shard.number,n].append(e)
                if visited != group.rows:
                    raise ValueError('Incomplete supplemental source group')
    if sum(len(v) for v in located.values()) != sum(map(len, by_row.values())):
        raise ValueError('Some additions could not be verified')
    for key, entries in located.items():
        if len(entries) != len(set(entries)):
            raise ValueError('Supplement contains a duplicate coordinate')
        located[key] = sorted(entries, key=_coordinate)
    return located, evidence


def _select_contexts(rows, pinned, limit, seed):
    """Prefer different documents among equal strings, then additional contexts if space remains."""
    if len(pinned) > limit:
        raise ValueError('More approved supplemental contexts than the verbatim limit')
    chosen = set(pinned)
    docs = {r for r, _, _ in chosen}
    prefix = f'{source.REVISION}:{seed}:'.encode('ascii')

    def rank(c):
        return hashlib.sha256(prefix + struct.pack('>QQQ', *c)).digest(), c

    ordered = sorted(rows, key=rank)
    # Each source document ranks by its own hash, independent of how many times it repeats this sentence.
    doc_order = sorted({c[0] for c in rows} - docs,
                       key=lambda r: (hashlib.sha256(prefix + struct.pack('>Q', r)).digest(), r))
    best_by_doc = {}
    for c in ordered:
        best_by_doc.setdefault(c[0], c)
    for row in doc_order[:limit - len(chosen)]:
        chosen.add(best_by_doc[row])
    for c in ordered:
        if len(chosen) == limit:
            break
        chosen.add(c)
    return chosen


def _index_repetitions(base, policy, additions, scratch, db, limit, seed):
    # A bucket contains coordinates and digests only. Its size does not depend on available RAM.
    paths = [scratch / f'{i:02x}.bin' for i in range(256)]
    protected = defaultdict(set)
    for entries in additions.values():
        for e in entries:
            protected[e.digest].add(_coordinate(e))
    with ExitStack() as files:
        handles = {}
        for s in source.shards():
            with manifest.ShardManifest(base, s, policy, readonly=True) as m:
                for group, entries, _ in m.blocks():
                    extra = additions.get((s.number, group.number), ())
                    for e in manifest._ordered(group, _combine(entries, extra)):
                        bucket = e.digest[0]
                        if bucket not in handles:
                            handles[bucket] = files.enter_context(paths[bucket].open('wb'))
                        handles[bucket].write(PACK.pack(e.digest, *_coordinate(e)))
    db.execute('CREATE TABLE retained (digest BLOB PRIMARY KEY, coordinates TEXT NOT NULL) WITHOUT ROWID')
    unique = limited = omitted = 0
    for path in paths:
        if not path.exists():
            continue
        records = sorted(PACK.iter_unpack(path.read_bytes()))
        path.unlink()
        with db:
            for digest, occurrences in itertools.groupby(records, lambda r:r[0]):
                coordinates = [r[1:] for r in occurrences]
                unique += 1
                if len(coordinates) <= limit:
                    continue
                retained = _select_contexts(coordinates, protected.get(digest, set()), limit, seed)
                db.execute('INSERT INTO retained VALUES (?,?)', (digest, json.dumps(sorted(retained))))
                limited += 1
                omitted += len(coordinates) - len(retained)
    return {'distinct_surfaces':unique, 'surfaces_limited':limited, 'copies_omitted':omitted}


def _allowed(db, entries):
    digests = list({e.digest for e in entries})
    allowed = {}
    for i in range(0,len(digests),500):
        batch = digests[i:i+500]
        marks = ','.join('?' for _ in batch)
        for digest, coords in db.execute(f'SELECT digest,coordinates FROM retained WHERE digest IN ({marks})', batch):
            allowed[digest] = {tuple(c) for c in json.loads(coords)}
    return [e for e in entries if e.digest not in allowed or _coordinate(e) in allowed[e.digest]]


def assemble(base, destination, *, limit, seed=SEED, supplements=None, external=None, model_directory=None):
    if limit < 1:
        raise ValueError('Retain at least one occurrence of each eligible surface')
    if base.resolve() == destination.resolve() or (destination / 'freeze.json').exists():
        raise ValueError('Use a separate unfrozen output directory')
    settings = json.loads((base / 'policy.json').read_bytes())
    policy = hashlib.sha256(manifest.canonical(settings)).hexdigest()
    inventory = manifest._inventory(base, policy, False)
    additions, evidence = _resolve_supplements(supplements, base, policy, model_directory=model_directory)
    supplement_groups = defaultdict(list)
    for shard, group in sorted(additions):
        supplement_groups[str(shard)].append(group)
    recipe = {'method':'limit_identical_surfaces', 'source':source.REVISION, 'frame_recipe':settings['frame_recipe'],
              'base_policy':policy, 'base_inventory_sha256':hashlib.sha256(manifest.canonical(inventory)).hexdigest(),
              'max_identical':limit, 'draw_seed':seed, 'requires_quality_review':True, 'requires_inventory_review':True,
              'implementation_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}
    companion = None
    if external is not None:
        import external_selection
        companion = json.loads(Path(external).read_bytes())
        external_selection.verify(companion, replay=True)
        recipe["external_selection_sha256"] = hashlib.sha256(manifest.canonical(companion)).hexdigest()
    if additions:
        import privacy_context
        recipe.update(supplemental_groups=dict(supplement_groups),
                      supplement_sha256=hashlib.sha256(manifest.canonical(evidence)).hexdigest(),
                      supplemental_privacy_sha256=hashlib.sha256(Path(privacy_context.__file__).read_bytes()).hexdigest())
    destination.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination.parent, prefix='.span-counts-') as scratch:
        with closing(sqlite3.connect(Path(scratch)/'repetitions.sqlite')) as db:
            stats = _index_repetitions(base, policy, additions, Path(scratch), db, limit, seed)
            out_policy = manifest.initialize(destination, recipe)
            manifest._publish(destination / 'base-policy.json', manifest.canonical(settings) + b'\n')
            if companion is not None:
                manifest._publish(destination / 'external-selection.json', manifest.canonical(companion) + b"\n")
            if additions:
                manifest._publish(destination / 'supplements.json', manifest.canonical(evidence) + b'\n')
            for shard in source.shards():
                with manifest.ShardManifest(base, shard, policy, readonly=True) as src, manifest.ShardManifest(destination, shard, out_policy) as dst:
                    outside = []
                    for group, entries, _, phase in src.blocks(with_disposition=True):
                        extra = additions.get((shard.number,group.number), ())
                        if phase == 'outside_frame' and not extra:
                            outside.append(group)
                        elif not dst.has_group(group, expected='assessed'):
                            merged = _combine(entries, extra)
                            dst.write_group(group, _allowed(db, merged), visited_rows=group.rows)
                    dst.mark_outside_frame(outside)
    result = manifest.candidate_status(destination)
    result.update(stats, base_selections=inventory['sentences'], supplemental_entries=sum(map(len, additions.values())))
    manifest._publish(destination / 'assembly.json', manifest.canonical(result) + b'\n')
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('base', type=Path)
    parser.add_argument('destination', type=Path)
    parser.add_argument('--max-identical', type=int, required=True)
    parser.add_argument('--seed', type=int, default=SEED)
    parser.add_argument('--supplements', type=Path, action='append', help='Verified supplement set; repeat to combine sets')
    parser.add_argument("--external-selection", type=Path, help="Approved independently published literary selection")
    parser.add_argument("--model-directory", type=Path, help="Local precision-model assets when required by the policy")
    args = parser.parse_args()
    print(json.dumps(assemble(args.base, args.destination, limit=args.max_identical, seed=args.seed, supplements=args.supplements, external=args.external_selection,
                              model_directory=args.model_directory)))


if __name__ == '__main__':
    main()
