"""Compare both native pre-cap and post-cap selection passes on the first six committed Q5 shards."""

import argparse
from collections import Counter
from contextlib import closing
import hashlib
import json
from pathlib import Path
import sqlite3
import tempfile
from unittest.mock import patch

import assemble_selection as assembly
import audit_final_selection as audit
import audit_tutoring_inventory as campaign
import line_wrap_mask as boundary
import locality_mask
import precision_preflight as preflight
import review_matched_precision_losses as reference
import selection_manifest as manifest
import source_snapshot as source
import tutoring_reuse


ROOT = Path(__file__).resolve().parents[1]
OMISSION_SHA = '3efd9cb64be825171372023531c62a1b817fe768de1114af605a7f97295ba049'
CAP = 3


def preflight_entries(state, q5):
    frozen = json.loads((ROOT / 'docs/precision-production-preflight.json').read_bytes())
    replay = preflight.prepare(state / 'candidate-04-polished/candidates', q5)
    preflight.verify_aggregate(replay, frozen)
    _, selected, contexts = replay
    verified = set()
    for row, index in selected['retained']:
        parts, hidden = contexts[row]
        part = parts[index]
        if index in hidden:
            raise ValueError("Unexpected private preflight occurrence")
        verified.add(manifest.Entry(row, part.start, part.end, manifest.text_digest(part.text)))
    if len(verified) != 36:
        raise ValueError("Expected the entire original retained draw")
    return verified


def prefix_masks(state, q5, settings, policy, shards, private):
    masks = state / 'release-candidate-02/line-wrap-masks'
    receipts = []
    for shard in shards:
        with boundary.open_shard(masks, q5, shard, policy) as mask:
            receipts.append(mask.receipt)
    wrap = {'shards': receipts, **{key: sum(r[key] for r in receipts)
                                  for key in ('groups', 'upstream', 'excluded', 'remaining')}}

    # The nine-shard preview excluded reserved groups. Scan every committed digest on this fixed prefix.
    raw = (state / 'diagnostics/tutoring-reuse/registered-surfaces.bin').read_bytes()
    if hashlib.sha256(raw).hexdigest() != locality_mask.INDEX_SHA:
        raise ValueError("Unrecognized registered surface index")
    needles = {raw[i:i + 16] for i in range(0, len(raw), 16)}
    hits, counts, signature = campaign.scan(q5, settings, shards, needles, include_reserved=True)
    if hits:
        raise ValueError("Prefix no longer has its recorded zero locality shortlist")
    rows_digest = locality_mask.digest([])
    summaries = []
    for s, wrapped in zip(signature, receipts, strict=True):
        if (s['logical_sha256'], s['scanned_occurrences']) != (wrapped['shard_sha256'], wrapped['upstream']):
            raise ValueError("The two filters refer to different committed inputs")
        summaries.append({**s, 'matched_occurrences': 0, 'entries_sha256': rows_digest,
                          **dict.fromkeys(locality_mask.KINDS, 0)})
        (private / f"{s['number']:03d}.json").write_bytes(b'[]\n')
    # These are scoped reader inputs. A complete release requires its separate all-shard public proofs.
    locality = {'shard_summaries': summaries, 'matched_occurrences': 0, 'scanned': counts['occurrences']}
    return assembly.PreCapFilters(masks, wrap, private, locality), counts


def prefix_additions(q5, policy, state, shards, work):
    incoming = assembly.load_supplements([ROOT / 'docs' / (n + '.json') for n in reference.SUPPLEMENTS])
    if assembly._fingerprint(incoming) != reference.SUPPLEMENT_DIGEST or len(incoming['entries']) != 65:
        raise ValueError("Unexpected approved supplements")
    end = shards[-1].first_row + shards[-1].rows
    selected = [e for e in incoming['entries'] if e['row'] < end]
    path = work / 'supplements.json'
    path.write_bytes(manifest.canonical({**incoming, 'entries': selected}))
    additions, _ = assembly._resolve_supplements(
        path, q5, policy, model_directory=state / 'models/rinna-gpt2-xsmall-int8',
        boundary_flags=boundary.flags, locality_rules=tutoring_reuse.load_registry())
    return additions


def post_cap_compare(q5, policy, shards, additions, filters, revised, targets, preflight_controls, scratch):
    stats = []
    matches = [assembly.FilterMatches(), assembly.FilterMatches()]
    replay = [assembly.FilterMatches(), assembly.FilterMatches()]
    arms = (filters, revised)
    sums = [hashlib.sha256(), hashlib.sha256()]
    protected = {e for entries in additions.values() for e in entries}
    kept_controls = [set(), set()]
    kept_additions = [set(), set()]
    before_targets = Counter()
    removed = set()
    total = [0, 0]
    with closing(sqlite3.connect(':memory:')) as original, closing(sqlite3.connect(':memory:')) as revised_db:
        indexes = (original, revised_db)
        # This diagnostic runs in its own process. Only the native index pass reads the catalog globally.
        for arm, index, observed in zip(arms, indexes, matches, strict=True):
            with patch.object(source, 'shards', return_value=shards):
                stats.append(assembly._index_repetitions(q5, policy, additions, scratch, index,
                                                         CAP, assembly.SEED, arm, observed))
        for shard in shards:
            streams = [assembly._assembly_groups(q5, policy, shard, additions, arm, obs)
                       for arm, obs in zip(arms, replay, strict=True)]
            for (left, original_entries, phase), (right, revised_entries, revised_phase) in zip(*streams, strict=True):
                if left != right or phase != revised_phase:
                    raise ValueError("A group changed source geometry or disposition")
                lists = [assembly._allowed(index, entries) for index, entries in
                         zip(indexes, (original_entries, revised_entries), strict=True)]
                baseline, updated = lists
                signed = set()
                for entry in baseline:
                    if entry.digest in targets:
                        before_targets[entry.digest] += 1
                        if hashlib.sha256(entry.sentence_id.encode('ascii')).hexdigest() in targets[entry.digest]:
                            signed.add(entry)
                if [e for e in baseline if e not in signed] != updated:
                    raise ValueError("New native post-cap selection differs beyond the signed occurrences")
                removed.update(signed)
                for i, entries in enumerate(lists):
                    total[i] += len(entries)
                    kept_controls[i].update(preflight_controls.intersection(entries))
                    kept_additions[i].update(protected.intersection(entries))
                    for e in entries:
                        sums[i].update(assembly.PACK.pack(e.digest, *assembly._coordinate(e)))

    expected = set().union(*targets.values())
    if (matches != replay or set(matches[1].reviewed_shards) != expected or len(removed) != len(expected)
            or not removed <= preflight_controls or kept_controls[0] - removed != kept_controls[1]
            or any(found != protected for found in kept_additions)):
        raise ValueError("Index, replay, signed membership, control or supplement check failed")
    counts = {name: {k: st[k] for k in ('eligible_with_supplements', 'distinct_surfaces',
                                         'surfaces_limited', 'copies_omitted')} |
                     {'post_cap_occurrences': total[i], 'ordered_membership_sha256': sums[i].hexdigest()}
              for i, (name, st) in enumerate(zip(('before', 'after'), stats, strict=True))}
    return {**counts, 'signed_removals': len(removed), 'other_additions_or_removals': 0,
            'old_post_cap_occurrences_with_either_signed_surface': before_targets.total(),
            'preflight_q5_draw': len(preflight_controls),
            'other_preflight_controls_in_old_output': len(kept_controls[0] - removed),
            'other_preflight_controls_in_new_output': len(kept_controls[1]),
            'approved_web_additions_preserved_in_both': len(protected),
            'two_pass_observations_equal': True}


def assess(state):
    q5 = state / 'candidate-05-precision/candidates'
    settings, policy = audit.policy(q5)
    if policy != preflight.PRECISION:
        raise ValueError("Unexpected Q5 recipe")
    evidence = json.loads((ROOT / 'docs/reviewed-malformed-omissions.json').read_bytes())
    if assembly._fingerprint(evidence) != OMISSION_SHA:
        raise ValueError("Unexpected omission review")
    targets = assembly._reviewed_targets(evidence, policy)
    shards = source.shards()[:preflight.SHARDS]
    known = preflight_entries(state, q5)
    with tempfile.TemporaryDirectory() as directory:
        work = Path(directory)
        private = work / 'locality'
        private.mkdir()
        baseline, scanned = prefix_masks(state, q5, settings, policy, shards, private)
        changed = assembly.PreCapFilters(baseline.boundary_directory, baseline.boundary, private, baseline.locality, targets)
        additions = prefix_additions(q5, policy, state, shards, work)
        compare = post_cap_compare(q5, policy, shards, additions, baseline, changed, targets, known, work)
    return {'scope': 'Two complete native index/selection passes per arm, cap within the fixed six-shard prefix',
            'source_revision': source.REVISION, 'precision_policy_sha256': policy, 'prefix_shards': len(shards),
            'q5_occurrences': scanned['occurrences'], 'assessed_groups': scanned['groups'],
            'q5_logical_shards_sha256': assembly._fingerprint([s['shard_sha256'] for s in baseline.boundary['shards']]),
            'verified_boundary_receipts_sha256': assembly._fingerprint(baseline.boundary['shards']),
            'boundary_excluded': baseline.boundary['excluded'], 'locality_shortlist_including_reserved': 0,
            'locality_surface_index_sha256': locality_mask.INDEX_SHA, 'approved_supplements_sha256': reference.SUPPLEMENT_DIGEST,
            'reviewed_omissions_sha256': OMISSION_SHA, 'cap': CAP, 'seed': assembly.SEED,
            'assembly_implementation_sha256': hashlib.sha256(Path(assembly.__file__).read_bytes()).hexdigest(),
            'comparison': compare}


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('state', type=Path)
    cli.add_argument('--output', type=Path, required=True)
    args = cli.parse_args()
    try:
        report = assess(args.state)
    except Exception as exc:
        raise SystemExit(f"Prefix comparison failed ({type(exc).__name__})") from None
    manifest._publish(args.output, (json.dumps(report, indent=2, sort_keys=True) + '\n').encode())
