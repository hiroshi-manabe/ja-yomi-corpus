"""Bound duplicate competition for the source-verified exact-run site witnesses, without source downloads."""
import argparse
from bisect import bisect_right
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path

import assemble_selection as assembly
import audit_final_selection as audit
import audit_reviewed_omissions as prior
import coverage_final as coverage
import line_wrap_mask as boundary
import locality_mask
import publisher_witness_retention as released
import review_matched_precision_losses as web
import selection_manifest as manifest
import source_snapshot as source
import specialist_preassembly_proof as predecessor


SOURCE_STUDY_SHA = '5338aa60f21bb14cd8d29923e95037f510e75c682ac1ef23444f3ae5a7e57239'


def entered(witnesses):
    result = {}
    for item in witnesses:
        key = item['sentence_id_sha256']
        surface = bytes.fromhex(item['surface_blake2b128'])
        site = item['site_hash']
        if (set(item) != {'sentence_id_sha256', 'surface_blake2b128', 'site_hash'}
                or len(bytes.fromhex(key)) != 32 or len(surface) != 16 or len(bytes.fromhex(site)) != 12 or key in result):
            raise ValueError('Invalid or repeated witness commitment')
        result[key] = (surface, site)
    return result


def assess(state, survey, witnesses):
    full = predecessor.read(state / 'release-candidate-02/polished-inventory.json')
    q4 = state / 'candidate-04-polished/candidates'
    q5 = state / 'candidate-05-precision/candidates'
    settings, policy = audit.policy(q5)
    wanted = entered(witnesses)
    if (not wanted or web.digest(survey) != SOURCE_STUDY_SHA or web.digest(full) != predecessor.Q4_INVENTORY or full['policy_sha256'] != audit.policy(q4)[1]
            or settings['base_policy'] != full['policy_sha256'] or policy != boundary.Q5
            or survey['source_revision'] != source.REVISION or survey['q5_policy'] != policy
            or survey['witnesses_sha256'] != web.digest(witnesses) or len(wanted) != survey['counts']['eligible_exact_centers']
            or survey['eligible_exact_sites'] != len({v[1] for v in wanted.values()})
            or survey['reviewed_omissions_sha256'] != prior.EVIDENCE_SHA256
            or survey['locality_registry_sha256'] != locality_mask.REGISTRY_SHA):
        raise ValueError('Source study, positive commitments, or upstream ancestry differs')
    surface_coords = predecessor.q4_competitors(q4, full, {value[0] for value in wanted.values()})
    approved = assembly.load_supplements([web.DOCS / (n + '.json') for n in web.SUPPLEMENTS])
    if web.digest(approved) != web.SUPPLEMENT_DIGEST:
        raise ValueError('The 65 approved additions differ from the declared assembly')
    extras = defaultdict(set)
    for item in approved['entries']:
        digest = bytes.fromhex(item['digest'])
        if digest in surface_coords:
            extras[digest].add((item['row'], item['start'], item['end']))

    signed_evidence = predecessor.read(web.DOCS / 'reviewed-malformed-omissions.json')
    if web.digest(signed_evidence) != prior.EVIDENCE_SHA256:
        raise ValueError('Reviewed omission evidence changed')
    signed = assembly._reviewed_targets(signed_evidence, policy)
    catalog = source.shards()
    ends = [s.first_row + s.rows for s in catalog]
    blocks = defaultdict(list)
    located = set()
    for digest, coords in surface_coords.items():
        for coord in coords:
            e = manifest.Entry(*coord, digest)
            key = hashlib.sha256(e.sentence_id.encode('ascii')).hexdigest()
            if key in wanted:
                if key in located or wanted[key][0] != digest:
                    raise ValueError('Review commitment and surface disagree')
                located.add(key)
                blocks[bisect_right(ends, e.row)].append((key, e))
    if located != set(wanted):
        raise ValueError('A reviewed occurrence is missing from Q4')

    sites, pages = set(), set()
    bounds = Counter()
    q4_counts = Counter()
    extra_counts = Counter()
    certified = 0
    for number, items in sorted(blocks.items()):
        shard = catalog[number]
        if predecessor.read(q5 / 'provenance' / f'{number:03d}.json')['base'] != full['shards'][number]:
            raise ValueError('Q5 occurrence is missing its checked Q4 parent')
        with (manifest.ShardManifest(q5, shard, policy, readonly=True) as saved,
              boundary.open_shard(state / 'release-candidate-02/line-wrap-masks', q5, shard, policy) as mask):
            for key, e in items:
                group_no, = saved.db.execute('SELECT group_id FROM groups WHERE first_row<=? AND first_row+rows>?',
                                             (e.row, e.row)).fetchone()
                group, original = audit.block(saved, group_no)
                if e not in mask.for_group(group, original) or key in signed.get(e.digest, ()):
                    raise ValueError('Bound source-study witness disappeared at Q5 or an earlier filter')
                before = surface_coords[e.digest]
                supplements = extras[e.digest]
                bound = len(before | supplements)
                bounds[bound] += 1
                q4_counts[len(before)] += 1
                extra_counts[len(supplements)] += 1
                if bound <= 3:
                    certified += 1
                    sites.add(wanted[key][1])
                    pages.add(e.row)
    return {
        'scope': 'Positive-only lower bound under the configured three-copy assembly',
        'spelling': survey['spelling'], 'source_revision': source.REVISION, 'source_study_sha256': web.digest(survey),
        'source_witnesses_sha256': survey['witnesses_sha256'], 'candidate_occurrences': len(wanted),
        'complete_q4_inventory_sha256': predecessor.Q4_INVENTORY, 'q4_shards_checked': len(full['shards']),
        'q4_occurrences_checked': full['sentences'], 'q5_policy_sha256': policy,
        'boundary_profile_sha256': web.digest(boundary.profile()), 'locality_registry_sha256': locality_mask.REGISTRY_SHA,
        'reviewed_omissions_sha256': prior.EVIDENCE_SHA256, 'approved_web_sha256': web.SUPPLEMENT_DIGEST,
        'web_additions_checked': len(approved['entries']), 'identical_surface_cap': 3,
        'assembly_implementation_sha256': hashlib.sha256(Path(assembly.__file__).read_bytes()).hexdigest(),
        'q4_occurrences_per_witness_surface_histogram': dict(sorted(q4_counts.items())),
        'supplement_occurrences_per_witness_surface_histogram': dict(sorted(extra_counts.items())),
        'distinct_competitor_bound_per_witness_histogram': dict(sorted(bounds.items())),
        'guaranteed_occurrences': certified, 'guaranteed_distinct_pages': len(pages),
        'guaranteed_distinct_coarse_sites': len(sites), 'site_support_capped_at_four': min(len(sites), coverage.SITE_LIMIT),
        'final_inventory_verified': False,
    }


def final_membership(directory, survey, witnesses):
    wanted = entered(witnesses)
    if (not wanted or web.digest(survey) != SOURCE_STUDY_SHA or web.digest(witnesses) != survey['witnesses_sha256']
            or survey['source_revision'] != source.REVISION or survey['q5_policy'] != boundary.Q5):
        raise ValueError('Positive witness list differs from the original source study')
    settings, policy = audit.policy(directory)
    receipt = predecessor.read(directory / 'assembly.json')
    if (settings.get('base_policy') != boundary.Q5 or settings.get('method') != 'limit_identical_surfaces'
            or settings.get('max_identical') != 3 or settings.get('reviewed_omissions_sha256') != prior.EVIDENCE_SHA256
            or receipt['complete_shards'] != len(source.shards()) or receipt['policy_sha256'] != policy):
        raise ValueError('The complete assembled inventory is required')
    frozen = directory / 'freeze.json'
    if frozen.is_file():
        inventory = predecessor.read(frozen)
        review_hash = inventory.pop('review_sha256', None)
        review = predecessor.read(directory / 'quality-review.json')
        if (web.digest(review) != review_hash or review.get('inventory_sha256') != web.digest(inventory)
                or inventory['policy_sha256'] != policy or inventory['revision'] != source.REVISION):
            raise ValueError('The frozen inventory differs from its accepted review')
    else:
        inventory = manifest._inventory(directory, policy, False)
    if receipt['sentences'] != inventory['sentences']:
        raise ValueError('Assembled receipt and actual occurrence count differ')
    found = released.find_observed(directory, inventory, [(key,) for key in wanted])
    sites = {wanted[key][1] for key in found}
    return {'spelling': survey['spelling'], 'source_study_sha256': web.digest(survey),
            'source_witnesses_sha256': survey['witnesses_sha256'], 'assembled_inventory_sha256': web.digest(inventory),
            'witnesses_checked': len(wanted), 'actual_retained_witnesses': len(found),
            'actual_distinct_witness_sites': len(sites), 'site_support_capped_at_four': min(len(sites), coverage.SITE_LIMIT)}


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument('--state', type=Path, help='Bound competition under the configured assembly')
    mode.add_argument('--assembled', type=Path, help='Check actual final membership offline')
    cli.add_argument('survey', type=Path)
    cli.add_argument('witnesses', type=Path)
    cli.add_argument('--output', type=Path, required=True)
    args = cli.parse_args()
    survey = predecessor.read(args.survey)
    witnesses = predecessor.read(args.witnesses)
    result = (assess(args.state, survey, witnesses) if args.state is not None
              else final_membership(args.assembled, survey, witnesses))
    manifest._publish(args.output, (json.dumps(result, ensure_ascii=False, sort_keys=True, indent=2) + '\n').encode())
