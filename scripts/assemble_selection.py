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
from dataclasses import dataclass, field
from pathlib import Path

import selection_manifest as manifest
import source_snapshot as source


PACK = struct.Struct('>16sQQQ')
SEED = 2026111947
# The original unmasked policy pins the implementation at revision 47ee5f1.
# Preserve that selection identity for existing outputs and unconditional replays.
LEGACY_IMPLEMENTATION_SHA256 = 'ee1098c90ebc179a328fb819386096deeb6b937c0fbd5f7b486cf6773629831b'
BOUNDARY_IMPLEMENTATION_SHA256 = '95e0bea62f820d4ae426b86ad59fb3d281c0f1ee10be518794141ae9cf069f0f'
LOCALITY_IMPLEMENTATION_SHA256 = '60c263a7720a0e767a5557b93bc2560d49d990f6d879020b404bb773f217a08f'
REVIEWED_PRECISION_SHA256 = 'b65df807d14dd4d41db997a87cb410fc665e5edb2c5a5a7193391e0f76e654d6'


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


def _resolve_supplements(path, base, policy, *, model_directory=None, boundary_flags=None, locality_rules=None):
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
                columns = ('text', 'url') if qualified or locality_rules is not None else ('text',)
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
                    locality_hits = {}
                    if locality_rules is not None:
                        import tutoring_reuse
                        locality_hits = tutoring_reuse.matched_spans(record, locality_rules)
                    available = {(p.start, p.end): i for i, p in enumerate(parts) if i not in withheld}
                    for e in by_row[row]:
                        index = available.get((e.start, e.end))
                        if index is None:
                            raise ValueError('A reviewed addition failed the current privacy or boundary screen')
                        e.recover(text)
                        if boundary_flags is not None and boundary_flags(parts, privacy_hidden, index, text):
                            raise ValueError('A reviewed addition failed the pre-cap line-wrap check')
                        if (e.start, e.end) in locality_hits:
                            raise ValueError('A reviewed addition matched a verified locality template')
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


def _reviewed_targets(evidence, policy):
    """Index exact occurrence commitments by surface, validating the public evidence."""
    def hex_digest(value, length):
        return isinstance(value, str) and re.fullmatch(f'[0-9a-f]{{{length}}}', value) is not None

    if (not isinstance(evidence, dict)
            or set(evidence) != {'format', 'source_revision', 'precision_policy_sha256', 'review_frame_sha256', 'entries'}
            or evidence['format'] != 'ja-yomi-reviewed-occurrence-omissions-v1'
            or evidence['source_revision'] != source.REVISION
            or not evidence['precision_policy_sha256'] == policy == REVIEWED_PRECISION_SHA256
            or not hex_digest(evidence['review_frame_sha256'], 64)
            or not isinstance(evidence['entries'], list) or not evidence['entries']):
        raise ValueError('Invalid reviewed omission evidence or precision ancestry')
    targets = defaultdict(set)
    seen = set()
    for item in evidence['entries']:
        if (not isinstance(item, dict) or set(item) != {'surface_blake2b128', 'sentence_id_sha256', 'reason'}
                or item['reason'] != 'malformed' or not hex_digest(item['surface_blake2b128'], 32)
                or not hex_digest(item['sentence_id_sha256'], 64) or item['sentence_id_sha256'] in seen):
            raise ValueError('Invalid or duplicate reviewed occurrence commitment')
        seen.add(item['sentence_id_sha256'])
        targets[bytes.fromhex(item['surface_blake2b128'])].add(item['sentence_id_sha256'])
    return dict(targets)


def _omit_reviewed(entries, targets, seen, shard):
    removed = set()
    for entry in entries:
        ids = targets.get(entry.digest)
        if ids:
            identity = hashlib.sha256(entry.sentence_id.encode('utf-8')).hexdigest()
            if identity in ids:
                if identity in seen:
                    raise ValueError('A reviewed omission matched multiple precision occurrences')
                seen[identity] = shard
                removed.add(entry)
    return [entry for entry in entries if entry not in removed] if removed else entries


def _check_boundary_proof(settings, base_inventory):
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

def _check_locality_proof(settings, base_inventory):
    import locality_mask
    proof = settings['pre_cap_locality']
    locality_mask.validate_public(proof)
    if (settings.get('method') != 'limit_identical_surfaces' or settings.get('source') != source.REVISION
            or proof['source'] != base_inventory['revision'] or proof['source'] != source.REVISION
            or not proof['policy'] == settings['base_policy'] == base_inventory['policy_sha256']
            or not proof['inventory_sha256'] == settings['base_inventory_sha256'] == _fingerprint(base_inventory)
            or proof['scanned'] != base_inventory['sentences'] or proof['scanned_groups'] != base_inventory['assessed_groups']
            or len(proof['shard_summaries']) != len(base_inventory['shards'])):
        raise ValueError('Locality evidence differs from its declared Q5 ancestry or totals')
    for n, (receipt, q5) in enumerate(zip(proof['shard_summaries'], base_inventory['shards'], strict=True)):
        if (receipt['number'] != n or q5['number'] != n or receipt['logical_sha256'] != q5['logical_sha256']
                or receipt['scanned_occurrences'] != q5['sentences']):
            raise ValueError('Locality evidence does not match the upstream shard order, counts or logical digest')


def verify_pre_cap_binding(settings, base_inventory, *, final_inventory=None, assembly=None):
    """Check the ordered pre-cap exclusions against the original and final inventories."""
    boundary_fields = {'pre_cap_line_wrap_sha256', 'line_wrap_excluded', 'q5_after_line_wrap'}
    locality_fields = {'pre_cap_locality_sha256', 'locality_gross_excluded', 'locality_boundary_overlap',
                       'locality_excluded', 'q5_after_pre_cap_filters'}
    boundary = settings.get('pre_cap_line_wrap')
    locality = settings.get('pre_cap_locality')
    reviewed = settings.get('reviewed_omissions')
    reviewed_fields = {'reviewed_omissions_sha256', 'reviewed_occurrences_excluded', 'q5_after_reviewed_omissions'}
    reviewed_policy_fields = {'reviewed_omissions', 'reviewed_omissions_sha256', 'reviewed_omissions_by_shard'}
    if reviewed is None and (reviewed_policy_fields.intersection(settings)
                             or (assembly is not None and reviewed_fields.intersection(assembly))):
        raise ValueError('Unexpected reviewed omission totals without evidence')
    if boundary is None and ('pre_cap_line_wrap' in settings
                             or (assembly is not None and boundary_fields.intersection(assembly))):
        raise ValueError('Unexpected line-wrap totals without a matching policy')
    if locality is None and ('pre_cap_locality' in settings or 'pre_cap_locality_overlap_by_shard' in settings
                             or (assembly is not None and locality_fields.intersection(assembly))):
        raise ValueError('Unexpected locality evidence without a matching policy')
    if boundary is None and locality is None and reviewed is None:
        if assembly is not None and 'eligible_with_supplements' in assembly:
            raise ValueError('Unexpected pre-cap total without a matching policy')
        return

    if boundary is not None:
        _check_boundary_proof(settings, base_inventory)
    if locality is not None:
        _check_locality_proof(settings, base_inventory)
    inputs = base_inventory['shards']
    reviewed_counts = [0] * len(inputs)
    if reviewed is not None:
        _reviewed_targets(reviewed, settings.get('base_policy'))
        reviewed_counts = settings.get('reviewed_omissions_by_shard')
        if (settings.get('method') != 'limit_identical_surfaces'
                or not settings.get('source') == base_inventory.get('revision') == source.REVISION
                or settings['base_policy'] != base_inventory.get('policy_sha256')
                or settings.get('base_inventory_sha256') != _fingerprint(base_inventory)
                or settings.get('reviewed_omissions_sha256') != _fingerprint(reviewed)
                or type(reviewed_counts) is not list or len(reviewed_counts) != len(inputs)
                or any(type(value) is not int or value < 0 for value in reviewed_counts)
                or sum(reviewed_counts) != len(reviewed['entries'])):
            raise ValueError('Reviewed omission fingerprint, ancestry or shard counts differ')
    overlap_by_shard = settings.get('pre_cap_locality_overlap_by_shard') if locality is not None else [0] * len(inputs)
    if type(overlap_by_shard) is not list or len(overlap_by_shard) != len(inputs):
        raise ValueError('One overlap count is required in original Q5 shard order')
    remaining = []
    for n, q5 in enumerate(inputs):
        wrapped = boundary['shards'][n]['excluded'] if boundary is not None else 0
        matched = locality['shard_summaries'][n]['matched_occurrences'] if locality is not None else 0
        overlap = overlap_by_shard[n]
        if type(overlap) is not int or not max(0, wrapped + matched - q5['sentences']) <= overlap <= min(wrapped, matched):
            raise ValueError('Impossible overlap between pre-cap exclusions in a Q5 shard')
        eligible_in_shard = q5['sentences'] - wrapped - matched + overlap
        if reviewed is not None and (q5['number'] != n or reviewed_counts[n] > eligible_in_shard):
            raise ValueError('Reviewed omissions exceed available precision occurrences')
        remaining.append(eligible_in_shard - reviewed_counts[n])
    survivors = sum(remaining)
    policy_sha = _fingerprint(settings)
    positive_shard_growth = 0
    if final_inventory is not None:
        if (final_inventory.get('policy_sha256') != policy_sha or len(final_inventory['shards']) != len(inputs)
                or final_inventory['revision'] != source.REVISION or final_inventory['groups'] != base_inventory['groups']):
            raise ValueError('Final inventory differs from the pre-cap policy or source geometry')
        for n, final in enumerate(final_inventory['shards']):
            if (final['number'] != n or final['groups'] != inputs[n]['groups'] or final['rows'] != inputs[n]['rows']
                    or type(final['sentences']) is not int or final['sentences'] < 0):
                raise ValueError('Final shard geometry or sentence count differs from the pre-cap source')
            growth = max(0, final['sentences'] - remaining[n])
            if growth and str(n) not in settings.get('supplemental_groups', {}):
                raise ValueError('Final shard count exceeds its eligible pre-cap sources')
            positive_shard_growth += growth
        if final_inventory['sentences'] != sum(s['sentences'] for s in final_inventory['shards']):
            raise ValueError('Final inventory count differs from its shards')
    if assembly is None:
        return
    counts = {'base_selections': base_inventory['sentences']}
    if boundary is not None:
        counts.update(line_wrap_excluded=boundary['excluded'], q5_after_line_wrap=boundary['remaining'])
        if assembly.get('pre_cap_line_wrap_sha256') != _fingerprint(boundary):
            raise ValueError('Assembly cites a different line-wrap proof')
    if locality is not None:
        gross = locality['matched_occurrences']
        overlap = sum(overlap_by_shard)
        counts.update(locality_gross_excluded=gross, locality_boundary_overlap=overlap,
                      locality_excluded=gross-overlap, q5_after_pre_cap_filters=survivors + sum(reviewed_counts))
        if assembly.get('pre_cap_locality_sha256') != _fingerprint(locality):
            raise ValueError('Assembly cites a different locality proof')
    if reviewed is not None:
        counts.update(reviewed_occurrences_excluded=sum(reviewed_counts), q5_after_reviewed_omissions=survivors)
        if assembly.get('reviewed_omissions_sha256') != settings['reviewed_omissions_sha256']:
            raise ValueError('Assembly cites different reviewed omission evidence')
    count_keys = set(counts) | {'eligible_with_supplements', 'supplemental_entries', 'copies_omitted', 'sentences'}
    if any(type(assembly.get(k)) is not int or assembly[k] < 0 for k in count_keys):
        raise ValueError('Missing or invalid pre-cap assembly count')
    eligible = assembly['eligible_with_supplements']
    if (assembly.get('policy_sha256') != policy_sha or assembly.get('complete_shards') != len(inputs)
            or any(assembly[k] != v for k, v in counts.items())
            or bool(assembly['supplemental_entries']) != ('supplement_sha256' in settings)
            or not survivors <= eligible <= survivors + assembly['supplemental_entries']
            or assembly['sentences'] + assembly['copies_omitted'] != eligible
            or (final_inventory is not None and (final_inventory['sentences'] != assembly['sentences']
                                                  or positive_shard_growth > eligible - survivors))):
        raise ValueError('Pre-cap assembly counts differ from the final inventory, policy or cap')


# The existing release verifier also checks newer assemblies through this entry point.
verify_line_wrap_binding = verify_pre_cap_binding


@dataclass(frozen=True)
class PreCapFilters:
    boundary_directory: Path | None
    boundary: dict | None
    locality_directory: Path | None
    locality: dict | None
    reviewed_targets: dict | None = None


@dataclass
class FilterMatches:
    locality_overlaps: list = field(default_factory=list)
    reviewed_shards: dict = field(default_factory=dict)


def _assembly_groups(base, policy, shard, additions, filters, matches):
    """Apply verified masks in Q5 order, then exact reviewed occurrences, then approved additions."""
    with ExitStack() as stack:
        original = stack.enter_context(manifest.ShardManifest(base, shard, policy, readonly=True))
        boundary = locality = None
        locality_groups = frozenset()
        if filters.boundary is not None:
            import line_wrap_mask
            boundary = stack.enter_context(line_wrap_mask.open_shard(filters.boundary_directory, base, shard, policy))
            if boundary.receipt != filters.boundary['shards'][shard.number]:
                raise ValueError('Line-wrap shard receipt changed after aggregate verification')
        if filters.locality is not None:
            import locality_mask
            locality = stack.enter_context(locality_mask.open_shard(filters.locality_directory, shard.number, proof=filters.locality))
            if locality.receipt != filters.locality['shard_summaries'][shard.number]:
                raise ValueError('Locality shard receipt changed after aggregate verification')
            locality_groups = frozenset(locality.nonempty_groups())
        groups = upstream = wrapped = matched = overlap = 0
        for group, entries, _, phase in original.blocks(with_disposition=True):
            groups += 1
            upstream += len(entries)
            kept = entries if boundary is None else boundary.for_group(group, entries)
            wrapped += len(entries) - len(kept)
            if group.number in locality_groups:
                indices = locality.for_group(group.number, entries)
                if indices:
                    if any(type(i) is not int or not 0 <= i < len(entries) for i in indices):
                        raise ValueError('Locality ordinal outside original Q5 group')
                    hits = {entries[i] for i in indices}
                    matched += len(hits)
                    after = [e for e in kept if e not in hits]
                    overlap += len(hits) - (len(kept) - len(after))
                    kept = after
            if filters.reviewed_targets:
                kept = _omit_reviewed(kept, filters.reviewed_targets, matches.reviewed_shards, shard.number)
            extra = additions.get((shard.number, group.number), ())
            if extra and len(kept) != len(entries):
                dropped = {_coordinate(e) for e in entries} - {_coordinate(e) for e in kept}
                if any(_coordinate(e) in dropped for e in extra):
                    raise ValueError('Reviewed addition disagrees with a pre-cap exclusion')
            yield group, _combine(kept, extra), phase
        if boundary is not None:
            b = boundary.receipt
            if (b['shard'], b['groups'], b['upstream'], b['excluded'], b['remaining']) != (
                    shard.number, groups, upstream, wrapped, upstream - wrapped):
                raise ValueError('Observed line-wrap counts disagree with the verified shard receipt')
        if locality is not None:
            if (upstream, matched) != (locality.receipt['scanned_occurrences'], locality.receipt['matched_occurrences']):
                raise ValueError('Observed locality totals disagree with the verified shard receipt')
            matches.locality_overlaps.append(overlap)


def _index_repetitions(base, policy, additions, scratch, db, limit, seed, filters, matches):
    # A bucket contains coordinates and digests only. Its size does not depend on available RAM.
    paths = [scratch / f'{i:02x}.bin' for i in range(256)]
    protected = defaultdict(set)
    for entries in additions.values():
        for e in entries:
            protected[e.digest].add(_coordinate(e))
    with ExitStack() as files:
        handles = {}
        for s in source.shards():
            for group, entries, _ in _assembly_groups(base, policy, s, additions, filters, matches):
                for e in manifest._ordered(group, entries):
                    bucket = e.digest[0]
                    if bucket not in handles:
                        handles[bucket] = files.enter_context(paths[bucket].open('wb'))
                    handles[bucket].write(PACK.pack(e.digest, *_coordinate(e)))
    if filters.reviewed_targets and set(matches.reviewed_shards) != set().union(*filters.reviewed_targets.values()):
        raise ValueError('A reviewed occurrence was missing from Q5 or already excluded by a pre-cap mask')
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
    if filters.boundary is not None:
        stats.update(pre_cap_line_wrap_sha256=_fingerprint(filters.boundary),
                     line_wrap_excluded=filters.boundary['excluded'], q5_after_line_wrap=filters.boundary['remaining'])
    if filters.locality is not None:
        gross = filters.locality['matched_occurrences']
        overlap = sum(matches.locality_overlaps)
        after_boundary = stats.get('q5_after_line_wrap', filters.locality['scanned'])
        stats.update(pre_cap_locality_sha256=_fingerprint(filters.locality), locality_gross_excluded=gross,
                     locality_boundary_overlap=overlap, locality_excluded=gross-overlap,
                     q5_after_pre_cap_filters=after_boundary-gross+overlap)
    if filters.boundary is not None or filters.locality is not None or filters.reviewed_targets:
        stats['eligible_with_supplements'] = indexed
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
             line_wrap_mask=None, locality_mask=None, reviewed_omissions=None):
    if limit < 1:
        raise ValueError('Retain at least one occurrence of each eligible surface')
    if base.resolve() == destination.resolve() or (destination / 'freeze.json').exists():
        raise ValueError('Use a separate unfrozen output directory')
    settings = json.loads((base / 'policy.json').read_bytes())
    policy = hashlib.sha256(manifest.canonical(settings)).hexdigest()
    inventory = manifest._inventory(base, policy, False)
    inventory_sha = hashlib.sha256(manifest.canonical(inventory)).hexdigest()
    proof = boundary_flags = locality_proof = locality_rules = None
    implementation = LEGACY_IMPLEMENTATION_SHA256
    if line_wrap_mask is not None:
        import line_wrap_mask as masks
        proof = masks.verify(line_wrap_mask, base, policy, inventory)
        implementation = BOUNDARY_IMPLEMENTATION_SHA256
        boundary_flags = masks.flags
    if locality_mask is not None:
        import locality_mask as local_masks
        import tutoring_reuse
        locality_proof = local_masks.verify(locality_mask, base, policy, inventory)
        implementation = LOCALITY_IMPLEMENTATION_SHA256
        locality_rules = tutoring_reuse.load_registry()
    reviewed = targets = None
    if reviewed_omissions is not None:
        reviewed = json.loads(Path(reviewed_omissions).read_bytes())
        targets = _reviewed_targets(reviewed, policy)
        implementation = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    filters = PreCapFilters(line_wrap_mask, proof, locality_mask, locality_proof, targets)
    additions, evidence = _resolve_supplements(supplements, base, policy, model_directory=model_directory,
                                              boundary_flags=boundary_flags, locality_rules=locality_rules)
    supplement_groups = defaultdict(list)
    for shard, group in sorted(additions):
        supplement_groups[str(shard)].append(group)
    recipe = {'method':'limit_identical_surfaces', 'source':source.REVISION, 'frame_recipe':settings['frame_recipe'],
              'base_policy':policy, 'base_inventory_sha256':inventory_sha,
              'max_identical':limit, 'draw_seed':seed, 'requires_quality_review':True, 'requires_inventory_review':True,
              'implementation_sha256':implementation}
    if proof is not None:
        recipe['pre_cap_line_wrap'] = proof
        _check_boundary_proof(recipe, inventory)
    if locality_proof is not None:
        recipe['pre_cap_locality'] = locality_proof
        _check_locality_proof(recipe, inventory)
    if reviewed is not None:
        recipe.update(reviewed_omissions=reviewed, reviewed_omissions_sha256=_fingerprint(reviewed))
    has_pre_cap_exclusions = proof is not None or locality_proof is not None or reviewed is not None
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
            matches = FilterMatches()
            stats = _index_repetitions(base, policy, additions, Path(scratch), db, limit, seed, filters, matches)
            if locality_proof is not None:
                recipe['pre_cap_locality_overlap_by_shard'] = matches.locality_overlaps
            if reviewed is not None:
                by_shard = [0] * len(inventory['shards'])
                for shard_number in matches.reviewed_shards.values():
                    by_shard[shard_number] += 1
                recipe['reviewed_omissions_by_shard'] = by_shard
                after_masks = stats.get('q5_after_pre_cap_filters', stats.get('q5_after_line_wrap', inventory['sentences']))
                stats.update(reviewed_omissions_sha256=recipe['reviewed_omissions_sha256'],
                             reviewed_occurrences_excluded=len(matches.reviewed_shards),
                             q5_after_reviewed_omissions=after_masks - len(matches.reviewed_shards))
            if locality_proof is not None or reviewed is not None:
                verify_pre_cap_binding(recipe, inventory)
            out_policy = manifest.initialize(destination, recipe)
            manifest._publish(destination / 'base-policy.json', manifest.canonical(settings) + b'\n')
            if companion is not None:
                manifest._publish(destination / 'external-selection.json', manifest.canonical(companion) + b"\n")
            if additions:
                manifest._publish(destination / 'supplements.json', manifest.canonical(evidence) + b'\n')
            replay = FilterMatches()
            for shard in source.shards():
                with manifest.ShardManifest(destination, shard, out_policy) as dst:
                    outside = []
                    for group, entries, phase in _assembly_groups(base, policy, shard, additions, filters, replay):
                        if phase == 'outside_frame' and not entries:
                            outside.append(group)
                        elif has_pre_cap_exclusions or not dst.has_group(group, expected='assessed'):
                            dst.write_group(group, _allowed(db, entries), visited_rows=group.rows)
                    dst.mark_outside_frame(outside)
            if replay != matches:
                raise ValueError('Pre-cap matches changed between the two assembly passes')
    result = manifest.candidate_status(destination)
    result.update(stats, base_selections=inventory['sentences'], supplemental_entries=sum(map(len, additions.values())))
    verify_pre_cap_binding(recipe, inventory, assembly=result)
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
    parser.add_argument("--locality-mask", type=Path, help="Verified Q5 ledger for the reviewed cross-location campaign")
    parser.add_argument("--reviewed-omissions", type=Path, help="Exact reviewed Q5 occurrences to omit before the repetition cap")
    args = parser.parse_args()
    print(json.dumps(assemble(args.base, args.destination, limit=args.max_identical, seed=args.seed, supplements=args.supplements, external=args.external_selection,
                              model_directory=args.model_directory, line_wrap_mask=args.line_wrap_mask,
                              locality_mask=args.locality_mask, reviewed_omissions=args.reviewed_omissions)))


if __name__ == '__main__':
    main()
