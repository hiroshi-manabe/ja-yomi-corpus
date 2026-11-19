"""Check one exact katakana run in original Q5 centers on a fixed set of additional groups."""

import argparse
from collections import Counter, defaultdict
import hashlib
import json
import os
from pathlib import Path

import assemble_selection as assembly
import audit_final_selection as audit
import compare_precision_coverage as matched
from coverage_final import site_hash
from kana_balance import CARRIERS
import line_wrap_mask as boundary
import locality_mask
from precision_policy import PrecisionPolicy
from projected_parquet import ProjectedShardReader
import review_matched_precision_losses as reference
from reviewed_omission_prefix import OMISSION_SHA
import selection_manifest as manifest
import source_snapshot as source
import tutoring_reuse

SHARDS = 24
GOAL = 6
DOCS = Path(__file__).resolve().parents[1] / 'docs'


def literal_runs(term, surface, original, offset):
    """Require a complete run in both the stored center and the unsliced original page."""
    count = 0
    for match in CARRIERS.finditer(surface):
        if match[0] == term:
            start, end = offset + match.start(), offset + match.end()
            left = original[start - 1:start] if start else ''
            if not CARRIERS.fullmatch(left) and not CARRIERS.fullmatch(original[end:end + 1]):
                count += 1
    return count


def digest(obj):
    return hashlib.sha256(manifest.canonical(obj)).hexdigest()


def group_order(shard, settings, db, history):
    excluded = {matched.group_number(shard, settings), audit.register_group(shard)[0]}
    excluded.update(audit.frame_group(shard, settings, **mode)[0]
                    for mode in ({}, {'prospective': True}, {'final': True}))
    groups = manifest.expected_frame(settings, shard) - excluded

    # Prefer previously reserved pages when possible, using geometry only.
    def rank(n):
        first, rows = db.db.execute('SELECT first_row,rows FROM groups WHERE group_id=?', (n,)).fetchone()
        return -sum(row in history for row in range(first, first + rows)), n

    return sorted(groups, key=rank)


def assess(state, term):
    if not CARRIERS.fullmatch(term) or not any('ァ' <= c <= 'ヺ' or 'ｦ' <= c <= 'ﾝ' for c in term):
        raise ValueError('Supply one literal katakana run')
    q5 = state / 'candidate-05-precision/candidates'
    q4 = state / 'candidate-04-polished/candidates'
    settings, policy = audit.policy(q5)
    polished, parent = audit.policy(q4)
    if policy != boundary.Q5 or parent != settings['base_policy']:
        raise ValueError('Q5 ancestry mismatch')
    history, _, _ = reference.known_rows(state)
    rules = tutoring_reuse.load_registry()
    registry_sha = hashlib.sha256(tutoring_reuse.REGISTRY.read_bytes()).hexdigest()
    evidence = json.loads((DOCS / 'reviewed-malformed-omissions.json').read_bytes())
    if digest(evidence) != OMISSION_SHA or registry_sha != locality_mask.REGISTRY_SHA:
        raise ValueError('Unexpected removal evidence')
    targets = assembly._reviewed_targets(evidence, policy)
    privacy = PrecisionPolicy(None)
    receipts, witnesses, documents, groups = [], [], set(), []
    counts = Counter()
    sites = set()
    for shard in source.shards()[:SHARDS]:
        with (manifest.ShardManifest(q5, shard, policy, readonly=True) as saved,
              boundary.open_shard(state / 'release-candidate-02/line-wrap-masks', q5, shard, policy) as mask,
              ProjectedShardReader(shard) as src):
            receipts.append(mask.receipt)
            for n in group_order(shard, settings, saved, history):
                g, centers = audit.block(saved, n)
                if g != src.groups[n]:
                    raise ValueError('Source group geometry mismatch')
                groups.append([shard.number, n])
                original = defaultdict(list)
                for e in centers:
                    original[e.row].append(e)
                accepted = set(mask.for_group(g, centers))
                counts['source_pages'] += g.rows
                counts['q5_centers'] += len(centers)
                counts['q5_pages'] += len(original)
                counts['boundary_eligible_q5_centers'] += len(accepted)
                for row, record in src.rows(n, ('text', 'url')):
                    text = record['text']
                    entries = original.pop(row, ())
                    if not entries or term not in text:
                        continue
                    for entry in entries:
                        surface = entry.recover(text)
                        matches = literal_runs(term, surface, text, entry.start)
                        if not matches:
                            continue
                        counts['exact_q5_centers'] += 1
                        counts['exact_q5_runs'] += matches
                        if entry not in accepted:
                            counts['exact_boundary_removed'] += 1
                            continue
                        if (entry.start, entry.end) in tutoring_reuse.matched_spans(record, rules):
                            counts['exact_locality_removed'] += 1
                            continue
                        commitment = hashlib.sha256(entry.sentence_id.encode('ascii')).hexdigest()
                        if commitment in targets.get(entry.digest, ()):
                            counts['exact_reviewed_removed'] += 1
                            continue
                        if not audit.allowed_source(text, polished) or privacy.privacy_hold(text):
                            raise ValueError('Unexpected private selected source')
                        parts, hidden = audit.evidence(record)
                        index = next(i for i, p in enumerate(parts) if (p.start, p.end) == (entry.start, entry.end))
                        if index in hidden:
                            raise ValueError('Unexpected private selected center')
                        site = site_hash(record['url'])
                        if not site:
                            raise ValueError('Missing witness site')
                        sites.add(site)
                        documents.add(row)
                        counts['eligible_exact_runs'] += matches
                        counts['eligible_exact_centers'] += 1
                        counts['eligible_exact_on_prior_reserved_pages'] += row in history
                        witnesses.append({'sentence_id_sha256': commitment,
                                          'surface_blake2b128': entry.digest.hex(), 'site_hash': site})
                if original:
                    raise ValueError('Missing Q5 source documents')
                if len(sites) >= GOAL:
                    break
            print(f'Checked {len(groups)} groups, {len(sites)} distinct sites', flush=True)
        if len(sites) >= GOAL:
            break
    witnesses.sort(key=lambda x: x['sentence_id_sha256'])
    return {
        'scope': 'Exact spelling in additional pre-assembly Q5 centers on completed, unsealed groups',
        'spelling': term, 'source_revision': source.REVISION, 'q5_policy': policy,
        'bound_shard_ceiling': SHARDS, 'stop_after_first_complete_group_with_sites': GOAL,
        'shards_checked': len(receipts), 'groups_checked': len(groups),
        'ordered_groups_sha256': digest(groups), 'boundary_receipts_sha256': digest(receipts),
        'locality_registry_sha256': registry_sha, 'reviewed_omissions_sha256': OMISSION_SHA,
        'context_review_history_sha256': reference.HISTORY_DIGEST,
        'counts': {k: counts[k] for k in (
            'source_pages', 'q5_pages', 'q5_centers', 'boundary_eligible_q5_centers',
            'exact_q5_centers', 'exact_q5_runs', 'exact_boundary_removed', 'exact_locality_removed',
            'exact_reviewed_removed', 'eligible_exact_runs', 'eligible_exact_centers',
            'eligible_exact_on_prior_reserved_pages')},
        'eligible_exact_pages': len(documents), 'eligible_exact_sites': len(sites),
        'witnesses_sha256': digest(witnesses)}, witnesses


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('state', type=Path)
    cli.add_argument('--spelling', required=True, help='Literal, unnormalized katakana run')
    cli.add_argument('--output', required=True, type=Path)
    cli.add_argument('--commitments', type=Path, help='Optional private, hash-only input for the independent cap proof')
    args = cli.parse_args()
    os.nice(8)
    try:
        result, hits = assess(args.state, args.spelling)
    except Exception as exc:
        raise SystemExit(f'Katakana run verification failed ({type(exc).__name__})') from None
    manifest._publish(args.output, (json.dumps(result, ensure_ascii=False, indent=2) + '\n').encode())
    if args.commitments:
        manifest._publish(args.commitments, manifest.canonical(hits) + b'\n')
