"""Prove pre-assembly survival for two accepted specialist occurrences without opening new pages."""

import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path

import assemble_selection as assembly
import audit_final_selection as audit
import line_wrap_mask as boundary
import line_wrap_validation_frame as frame
import locality_mask
import reserved_specialist_spellings as reserved
import review_matched_precision_losses as review
import selection_manifest as manifest
import source_snapshot as source
import tutoring_reuse

ROOT = Path(__file__).resolve().parents[1]
Q4_INVENTORY = "5a5f01e9f449232276c1ef7ec31056fc9b6280714f6b5ff59d2a18409b14efbe"
LOCALITY_RULES = "fd734f6c9e28162d618e1d874fb13f44062d7a2245b5ccd07b01d4b1afe59bcf"
ASSEMBLER = "60c263a7720a0e767a5557b93bc2560d49d990f6d879020b404bb773f217a08f"
LIMIT = 3


def read(path):
    return json.loads(path.read_bytes())


def identify(directory, policy, accepted, inventory):
    by_commitment = {key: term for term, key in accepted.items()}
    found = {}
    for number, group in frame.geometry():
        shard = source.shards()[number]
        allowed = frame.sampled_rows(number, group)
        with manifest.ShardManifest(directory, shard, policy, readonly=True) as db:
            actual, entries = audit.block(db, group.number)
        if actual != group:
            raise ValueError("Original positive geometry changed")
        for entry in entries:
            if entry.row not in allowed:
                continue
            commitment = hashlib.sha256(entry.sentence_id.encode('ascii')).hexdigest()
            term = by_commitment.get(commitment)
            if term is not None:
                parent = read(directory / 'provenance' / f'{number:03d}.json')
                if term in found or parent['base'] != inventory['shards'][number]:
                    raise ValueError("Q5 witness lacks an unambiguous bound Q4 parent")
                found[term] = (shard, group, entry)
    if set(found) != set(accepted):
        raise ValueError("A reviewed occurrence disappeared from its originally committed Q5 block")
    return found


def q4_competitors(directory, inventory, targets):
    """Collect coordinates of binary surface digests over every verified Q4 block."""
    matches = {value: set() for value in targets}
    checked = 0
    for shard, expected in zip(source.shards(), inventory['shards'], strict=True):
        if shard.number != expected['number']:
            raise ValueError("Unexpected inventory shard order")
        with manifest.ShardManifest(directory, shard, inventory['policy_sha256'], readonly=True) as db:
            logical = hashlib.sha256(db.header)
            shard_total = 0
            for group, entries, checksum, disposition in db.blocks(with_disposition=True):
                header = [group.number, group.first_row, group.rows, disposition, len(entries), checksum.hex()]
                logical.update(manifest.canonical(header) + b'\n')
                shard_total += len(entries)
                for entry in entries:
                    if entry.digest in matches:
                        matches[entry.digest].add(assembly._coordinate(entry))
            if logical.hexdigest() != expected['logical_sha256'] or shard_total != expected['sentences']:
                raise ValueError("Q4 payloads differ from the complete polished inventory")
            checked += shard_total
    if checked != inventory['sentences']:
        raise ValueError("Q4 upper bound is incomplete")
    return matches


def proof(state):
    release = state / 'release-candidate-02'
    full = read(release / 'polished-inventory.json')
    q4 = state / 'candidate-04-polished/candidates'
    q5 = state / 'candidate-05-precision/candidates'
    masks = release / 'line-wrap-masks'
    settings, policy = audit.policy(q5)
    if (review.digest(full) != Q4_INVENTORY or full['revision'] != source.REVISION
            or len(full['shards']) != len(source.shards()) or settings['base_policy'] != full['policy_sha256']
            or audit.policy(q4)[1] != full['policy_sha256'] or policy != boundary.Q5):
        raise ValueError("Expected the declared complete Q4 upper bound and precision policy")
    if hashlib.sha256(Path(assembly.__file__).read_bytes()).hexdigest() != ASSEMBLER:
        raise ValueError("Replay with the recorded assembly implementation")
    reference = read(ROOT / 'docs/reserved-specialist-spellings.json')
    approved = reference['reviewed_positives']['confirmed_sentence_id_sha256']
    if (reference['q5_policy'] != policy or reference['source_revision'] != source.REVISION
            or approved != reserved.ACCEPTED):
        raise ValueError("The two verified positive commitments differ")
    web = assembly.load_supplements([ROOT / 'docs' / (name + '.json') for name in review.SUPPLEMENTS])
    if review.digest(web) != review.SUPPLEMENT_DIGEST or len(web['entries']) != 65:
        raise ValueError("Unexpected approved web supplement set")

    found = identify(q5, policy, approved, full)
    competitors = q4_competitors(q4, full, (entry.digest for _, _, entry in found.values()))
    extras = defaultdict(set)
    for item in web['entries']:
        value = bytes.fromhex(item['digest'])
        if value in competitors:
            extras[value].add((item['row'], item['start'], item['end']))
    mask_proofs, counts = {}, {}
    for term, (shard, group, entry) in found.items():
        before = competitors[entry.digest]
        supplemental = extras[entry.digest]
        if assembly._coordinate(entry) not in before:
            raise ValueError("A precision witness is absent from the complete polished inventory")
        with (boundary.open_shard(masks, q5, shard, policy) as veto,
              manifest.ShardManifest(q5, shard, policy, readonly=True) as db):
            actual, original = audit.block(db, group.number)
            if actual != group or entry not in original:
                raise ValueError("Source-order binding for the witness changed")
            cleared = entry in veto.for_group(actual, original)
            mask_proofs[term] = review.digest(veto.receipt)
        counts[term] = {
            'q5_original_membership_confirmed': True,
            'completed_boundary_mask_accepts': cleared,
            'q4_identical_occurrences': len(before),
            'supplement_identical_occurrences': len(supplemental),
            'distinct_occurrence_upper_bound': len(before | supplemental),
            'same_occurrence_in_q4_and_supplements': len(before & supplemental),
        }

    registry = tutoring_reuse.load_registry()
    registry_sha = hashlib.sha256(tutoring_reuse.REGISTRY.read_bytes()).hexdigest()
    if locality_mask.software() != LOCALITY_RULES or registry_sha != locality_mask.REGISTRY_SHA:
        raise ValueError("Locality evidence or version changed")
    by_row = defaultdict(list)
    for term, (_, _, entry) in found.items():
        by_row[entry.row].append((term, entry))
    recovered = set()
    for row, record in source.selected_rows(by_row, ('text', 'url')):
        if row not in by_row or row in recovered:
            raise ValueError("Original source row mismatch")
        recovered.add(row)
        parts, withheld = audit.evidence(record)
        positions = {(part.start, part.end): i for i, part in enumerate(parts)}
        hits = tutoring_reuse.matched_spans(record, registry)
        for term, entry in by_row[row]:
            pos = positions.get((entry.start, entry.end))
            if (pos is None or withheld or parts[pos].text != entry.recover(record['text'])
                    or term not in parts[pos].text):
                raise ValueError("An authorized witness failed original surface verification")
            direct = not boundary.flags(parts, withheld, pos, record['text'])
            result = counts[term]
            if direct != result['completed_boundary_mask_accepts']:
                raise ValueError("Committed boundary mask disagrees with original-source replay")
            locality_accepts = (entry.start, entry.end) not in hits
            result['verified_locality_matcher_accepts'] = locality_accepts
            result['boundary_source_replay_agrees'] = True
            result['guaranteed_by_bound_under_declared_recipe'] = (
                direct and locality_accepts and result['distinct_occurrence_upper_bound'] <= LIMIT
            )
    if recovered != set(by_row):
        raise ValueError("Did not retrieve both original public witnesses")
    return {
        'scope': 'pre-assembly proof under the recorded Q5, masks, supplements and surface cap',
        'final_inventory_verified': False,
        'source_revision': source.REVISION,
        'q5_policy': policy,
        'complete_q4_inventory_sha256': Q4_INVENTORY,
        'q4_shards_checked': len(full['shards']),
        'q4_occurrences_checked': full['sentences'],
        'assembly_implementation_sha256': ASSEMBLER,
        'approved_web_evidence_sha256': review.SUPPLEMENT_DIGEST,
        'approved_web_occurrences_checked': len(web['entries']),
        'verbatim_occurrence_cap': LIMIT,
        'approved_witness_set_sha256': review.digest(approved),
        'boundary_profile_sha256': review.digest(boundary.profile()),
        'boundary_shard_receipt_sha256_by_spelling': mask_proofs,
        'locality_registry_sha256': registry_sha,
        'locality_implementation_sha256': LOCALITY_RULES,
        'per_spelling': counts,
    }


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('state', type=Path)
    cli.add_argument('--output', required=True, type=Path)
    args = cli.parse_args()
    try:
        result = proof(args.state)
    except Exception as exc:
        raise SystemExit(f"Pre-assembly witness check failed ({type(exc).__name__})") from None
    manifest._publish(args.output, (json.dumps(result, ensure_ascii=False, sort_keys=True, indent=2) + '\n').encode())
