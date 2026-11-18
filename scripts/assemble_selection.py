"""Assemble a candidate with bounded verbatim repetition and vetted FineWeb2 supplements."""

import argparse
import hashlib
import itertools
import json
import re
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
# The original unmasked policy pins the implementation at revision 47ee5f1.
# Preserve that selection identity for existing outputs and unconditional replays.
LEGACY_IMPLEMENTATION_SHA256 = 'ee1098c90ebc179a328fb819386096deeb6b937c0fbd5f7b486cf6773629831b'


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


def _resolve_supplements(path, base, policy, *, model_directory=None, boundary_flags=None):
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
                    privacy_hidden = withheld_fragment_indices(text, parts)
                    withheld = privacy_hidden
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
                    available = {(p.start, p.end): i for i, p in enumerate(parts) if i not in withheld}
                    for e in by_row[row]:
                        index = available.get((e.start, e.end))
                        if index is None:
                            raise ValueError('A reviewed addition failed the current privacy or boundary screen')
                        e.recover(text)
                        if boundary_flags is not None and boundary_flags(parts, privacy_hidden, index, text):
                            raise ValueError('A reviewed addition failed the pre-cap line-wrap check')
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


def _fingerprint(value):
    return hashlib.sha256(manifest.canonical(value)).hexdigest()


def verify_line_wrap_binding(settings, base_inventory, *, final_inventory=None, assembly=None):
    """Verify aggregate-only lineage and arithmetic, including after release recovery."""
    fields = {'pre_cap_line_wrap_sha256', 'line_wrap_excluded', 'q5_after_line_wrap', 'eligible_with_supplements'}
    if 'pre_cap_line_wrap' not in settings:
        if assembly is not None and fields.intersection(assembly):
            raise ValueError('Unexpected line-wrap totals without a matching policy')
        return

    import line_wrap_mask as masks
    proof = settings['pre_cap_line_wrap']
    totals = {'groups', 'upstream', 'excluded', 'remaining'}
    proof_keys = {'format', 'source', 'policy_sha256', 'inventory_sha256',
                  'rule_sha256', 'profile_sha256', 'profile', 'shards'} | totals
    profile = masks.profile()
    if (not isinstance(proof, dict) or set(proof) != proof_keys or proof['format'] != masks.FORMAT
            or proof['profile'] != profile or proof['profile_sha256'] != _fingerprint(profile)
            or proof['rule_sha256'] != profile['rule_sha256'] or settings.get('method') != 'limit_identical_surfaces'
            or not settings.get('source') == proof['source'] == base_inventory.get('revision') == source.REVISION
            or not settings.get('base_policy') == proof['policy_sha256'] == base_inventory.get('policy_sha256') == masks.Q5
            or not settings.get('base_inventory_sha256') == proof['inventory_sha256'] == _fingerprint(base_inventory)):
        raise ValueError('Line-wrap proof, rule or Q5 ancestry differs from the assembled policy')

    shards = proof['shards']
    if (not isinstance(shards, list) or len(shards) != len(source.shards())
            or len(shards) != len(base_inventory['shards'])):
        raise ValueError('Line-wrap proof has an incomplete source shard list')
    summed = dict.fromkeys(totals, 0)
    for n, (row, q5) in enumerate(zip(shards, base_inventory['shards'], strict=True)):
        if (not isinstance(row, dict) or set(row) != totals | {'shard', 'shard_sha256', 'root_sha256'}
                or any(type(row[k]) is not int or row[k] < 0 for k in totals | {'shard'})
                or row['shard'] != n or q5['number'] != n or row['groups'] != q5['groups']
                or row['shard_sha256'] != q5['logical_sha256'] or row['upstream'] != q5['sentences']
                or type(row['root_sha256']) is not str or not re.fullmatch(r'[0-9a-f]{64}', row['root_sha256'])
                or row['remaining'] + row['excluded'] != row['upstream']):
            raise ValueError('Line-wrap shard counts, order or digest differ from the verified shard')
        for key in totals:
            summed[key] += row[key]
    if (any(type(proof[k]) is not int or proof[k] != summed[k] for k in totals)
            or proof['upstream'] != base_inventory['sentences'] or proof['groups'] != base_inventory['groups']):
        raise ValueError('Line-wrap proof totals differ from its Q5 shards')

    policy_sha = _fingerprint(settings)
    if final_inventory is not None:
        if (final_inventory.get('policy_sha256') != policy_sha or len(final_inventory['shards']) != len(shards)
                or final_inventory['revision'] != proof['source'] or final_inventory['groups'] != proof['groups']):
            raise ValueError('Final inventory differs from the line-wrap policy or source geometry')
        positive_shard_growth = 0
        for n, final in enumerate(final_inventory['shards']):
            if (final['number'] != n or final['groups'] != shards[n]['groups']
                    or final['rows'] != base_inventory['shards'][n]['rows']
                    or type(final['sentences']) is not int or final['sentences'] < 0):
                raise ValueError('Final shard geometry or sentence count differs from the line-wrap source')
            growth = max(0, final['sentences'] - shards[n]['remaining'])
            if growth and str(n) not in settings.get('supplemental_groups', {}):
                raise ValueError('Final shard count exceeds its eligible line-wrap sources')
            positive_shard_growth += growth
        if final_inventory['sentences'] != sum(s['sentences'] for s in final_inventory['shards']):
            raise ValueError('Final line-wrap inventory count differs from its shards')
    if assembly is None:
        return
    count_keys = {'line_wrap_excluded', 'q5_after_line_wrap', 'eligible_with_supplements', 'base_selections',
                  'supplemental_entries', 'copies_omitted', 'sentences'}
    if any(type(assembly.get(k)) is not int or assembly[k] < 0 for k in count_keys):
        raise ValueError('Missing or invalid line-wrap assembly count')
    eligible = assembly['eligible_with_supplements']
    if (assembly.get('policy_sha256') != policy_sha or assembly.get('complete_shards') != len(shards)
            or assembly.get('pre_cap_line_wrap_sha256') != _fingerprint(proof)
            or assembly['line_wrap_excluded'] != proof['excluded'] or assembly['q5_after_line_wrap'] != proof['remaining']
            or assembly['base_selections'] != proof['upstream']
            or bool(assembly['supplemental_entries']) != ('supplement_sha256' in settings)
            or not proof['remaining'] <= eligible <= proof['remaining'] + assembly['supplemental_entries']
            or assembly['sentences'] + assembly['copies_omitted'] != eligible
            or (final_inventory is not None and (final_inventory['sentences'] != assembly['sentences']
                or positive_shard_growth > eligible - proof['remaining']))):
        raise ValueError('Line-wrap assembly counts differ from the final inventory, policy or cap')


def _assembly_groups(base, policy, shard, additions, mask_directory, proof):
    """Filter original Q5 ordinals before inserting any additional coordinates."""
    with ExitStack() as stack:
        original = stack.enter_context(manifest.ShardManifest(base, shard, policy, readonly=True))
        veto = None
        if mask_directory is not None:
            import line_wrap_mask
            veto = stack.enter_context(line_wrap_mask.open_shard(mask_directory, base, shard, policy))
            bound = proof['shards'][shard.number]
            if veto.receipt != bound:
                raise ValueError('Line-wrap shard receipt changed after aggregate verification')
        groups = upstream = excluded = 0
        for group, entries, _, phase in original.blocks(with_disposition=True):
            extra = additions.get((shard.number, group.number), ())
            if veto is not None:
                kept = veto.for_group(group, entries)
                groups += 1
                upstream += len(entries)
                excluded += len(entries) - len(kept)
                if extra and len(kept) != len(entries):
                    dropped = {_coordinate(e) for e in entries} - {_coordinate(e) for e in kept}
                    if any(_coordinate(e) in dropped for e in extra):
                        raise ValueError('Reviewed addition disagrees with the line-wrap mask')
                entries = kept
            yield group, _combine(entries, extra), phase
        if veto is not None:
            if (bound['shard'], bound['groups'], bound['upstream'], bound['excluded'], bound['remaining']) != (
                    shard.number, groups, upstream, excluded, upstream - excluded):
                raise ValueError('Observed line-wrap counts disagree with the verified shard receipt')


def _index_repetitions(base, policy, additions, scratch, db, limit, seed, mask_directory, proof):
    # A bucket contains coordinates and digests only. Its size does not depend on available RAM.
    paths = [scratch / f'{i:02x}.bin' for i in range(256)]
    protected = defaultdict(set)
    for entries in additions.values():
        for e in entries:
            protected[e.digest].add(_coordinate(e))
    with ExitStack() as files:
        handles = {}
        for s in source.shards():
            for group, entries, _ in _assembly_groups(base, policy, s, additions, mask_directory, proof):
                for e in manifest._ordered(group, entries):
                    bucket = e.digest[0]
                    if bucket not in handles:
                        handles[bucket] = files.enter_context(paths[bucket].open('wb'))
                    handles[bucket].write(PACK.pack(e.digest, *_coordinate(e)))
    db.execute('CREATE TABLE retained (digest BLOB PRIMARY KEY, coordinates TEXT NOT NULL) WITHOUT ROWID')
    unique = limited = omitted = indexed = 0
    for path in paths:
        if not path.exists():
            continue
        records = sorted(PACK.iter_unpack(path.read_bytes()))
        indexed += len(records)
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
    stats = {'distinct_surfaces':unique, 'surfaces_limited':limited, 'copies_omitted':omitted}
    if proof is not None:
        stats.update(pre_cap_line_wrap_sha256=hashlib.sha256(manifest.canonical(proof)).hexdigest(),
                     line_wrap_excluded=proof['excluded'], q5_after_line_wrap=proof['remaining'],
                     eligible_with_supplements=indexed)
    return stats


def _allowed(db, entries):
    digests = list({e.digest for e in entries})
    allowed = {}
    for i in range(0,len(digests),500):
        batch = digests[i:i+500]
        marks = ','.join('?' for _ in batch)
        for digest, coords in db.execute(f'SELECT digest,coordinates FROM retained WHERE digest IN ({marks})', batch):
            allowed[digest] = {tuple(c) for c in json.loads(coords)}
    return [e for e in entries if e.digest not in allowed or _coordinate(e) in allowed[e.digest]]


def assemble(base, destination, *, limit, seed=SEED, supplements=None, external=None, model_directory=None,
             line_wrap_mask=None):
    if limit < 1:
        raise ValueError('Retain at least one occurrence of each eligible surface')
    if base.resolve() == destination.resolve() or (destination / 'freeze.json').exists():
        raise ValueError('Use a separate unfrozen output directory')
    settings = json.loads((base / 'policy.json').read_bytes())
    policy = hashlib.sha256(manifest.canonical(settings)).hexdigest()
    inventory = manifest._inventory(base, policy, False)
    inventory_sha = hashlib.sha256(manifest.canonical(inventory)).hexdigest()
    proof = boundary_flags = None
    implementation = LEGACY_IMPLEMENTATION_SHA256
    if line_wrap_mask is not None:
        import line_wrap_mask as masks
        proof = masks.verify(line_wrap_mask, base, policy, inventory)
        implementation = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
        boundary_flags = masks.flags
    additions, evidence = _resolve_supplements(supplements, base, policy, model_directory=model_directory,
                                              boundary_flags=boundary_flags)
    supplement_groups = defaultdict(list)
    for shard, group in sorted(additions):
        supplement_groups[str(shard)].append(group)
    recipe = {'method':'limit_identical_surfaces', 'source':source.REVISION, 'frame_recipe':settings['frame_recipe'],
              'base_policy':policy, 'base_inventory_sha256':inventory_sha,
              'max_identical':limit, 'draw_seed':seed, 'requires_quality_review':True, 'requires_inventory_review':True,
              'implementation_sha256':implementation}
    if proof is not None:
        recipe['pre_cap_line_wrap'] = proof
        verify_line_wrap_binding(recipe, inventory)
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
            stats = _index_repetitions(base, policy, additions, Path(scratch), db, limit, seed, line_wrap_mask, proof)
            out_policy = manifest.initialize(destination, recipe)
            manifest._publish(destination / 'base-policy.json', manifest.canonical(settings) + b'\n')
            if companion is not None:
                manifest._publish(destination / 'external-selection.json', manifest.canonical(companion) + b"\n")
            if additions:
                manifest._publish(destination / 'supplements.json', manifest.canonical(evidence) + b'\n')
            for shard in source.shards():
                with manifest.ShardManifest(destination, shard, out_policy) as dst:
                    outside = []
                    for group, entries, phase in _assembly_groups(base, policy, shard, additions, line_wrap_mask, proof):
                        if phase == 'outside_frame' and not entries:
                            outside.append(group)
                        elif proof is not None or not dst.has_group(group, expected='assessed'):
                            dst.write_group(group, _allowed(db, entries), visited_rows=group.rows)
                    dst.mark_outside_frame(outside)
    result = manifest.candidate_status(destination)
    result.update(stats, base_selections=inventory['sentences'], supplemental_entries=sum(map(len, additions.values())))
    verify_line_wrap_binding(recipe, inventory, assembly=result)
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
    parser.add_argument("--line-wrap-mask", type=Path, help="Complete verified Q5 boundary mask, applied before repetition limits")
    args = parser.parse_args()
    print(json.dumps(assemble(args.base, args.destination, limit=args.max_identical, seed=args.seed, supplements=args.supplements, external=args.external_selection,
                              model_directory=args.model_directory, line_wrap_mask=args.line_wrap_mask)))


if __name__ == '__main__':
    main()
