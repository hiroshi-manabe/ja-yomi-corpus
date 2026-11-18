"""Replay the two accepted sets of expressive endings on their original FineWeb2 pages."""

import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import random

import archive_release
import assemble_selection
import audit_final_selection as audit
import line_wrap_mask
import precision_preflight
import selection_manifest as manifest
import source_snapshot as source
import tutoring_reuse


DOCS = Path(__file__).resolve().parents[1] / 'docs'
EARLIER = ['genre-supplements', 'qualified-topic-supplements', 'spelling-supplements']
ENDINGS = ['expressive-ending-supplements', 'rare-terminal-vowel-candidates']


def digest(value):
    return hashlib.sha256(manifest.canonical(value)).hexdigest()


def check(state):
    all_paths = [DOCS / (name + '.json') for name in EARLIER + ENDINGS]
    selected = assemble_selection.load_supplements(all_paths)
    archive_release._validate_metadata(selected)
    previous = json.loads((DOCS / 'expressive-ending-decision.json').read_bytes())
    vowels = json.loads(all_paths[-1].read_bytes())
    if (digest(assemble_selection.load_supplements(all_paths[:-1])) != previous['all_web_supplement_sha256']
            or previous['all_web_supplement_occurrences'] + len(vowels['entries']) != len(selected['entries'])):
        raise ValueError('The eight newly approved coordinates must add to the original reviewed sets')
    centers = [{k: e[k] for k in ('row', 'start', 'end', 'digest')} for e in vowels['entries']]
    centers.sort(key=lambda e: (e['row'], e['start'], e['end']))
    seed = 20261119990
    random.Random(seed).shuffle(centers)
    if digest(centers) != 'be30a873c14657f9a441f3b39d3957ea3a1da7157fec5c5935bc27f85173cdb8':
        raise ValueError('The new contexts differ from those independently reviewed')

    q5 = state / 'candidate-05-precision/candidates'
    _, policy = audit.policy(q5)
    if policy != precision_preflight.PRECISION:
        raise ValueError('Unexpected precision selection')
    located, evidence = assemble_selection._resolve_supplements(
        all_paths[-len(ENDINGS):], q5, policy, model_directory=state / 'models/rinna-gpt2-xsmall-int8',
        boundary_flags=line_wrap_mask.flags, locality_rules=tutoring_reuse.load_registry())
    per_page = Counter(e['row'] for e in evidence['entries'])
    for (shard, group), additions in located.items():
        with manifest.ShardManifest(q5, source.shards()[shard], policy, readonly=True) as handle:
            _, original = audit.block(handle, group)
        if set(original).intersection(additions):
            raise ValueError('An expressive addition is already present in the precision inventory')
        per_page.update(e.row for e in original if e.row in per_page)
    if sum(map(len, located.values())) != len(evidence['entries']):
        raise ValueError('Some expressive additions were not replayed')
    sites = defaultdict(list)
    for entry in evidence['entries']:
        sites[entry['spoken_ending']].append(entry['source_site_sha256'])
    return {
        'source_revision': source.REVISION, 'precision_policy_sha256': policy,
        'web_input_files': [p.name for p in all_paths], 'all_web_supplement_sha256': digest(selected),
        'all_web_supplement_occurrences': len(selected['entries']),
        'all_web_documents': len({e['row'] for e in selected['entries']}),
        'all_web_coarse_sites': len({e['source_site_sha256'] for e in selected['entries']}),
        'independent_vowel_review': {'approved_sha256': digest(vowels), 'reviewed': len(centers),
            'accepted': len(centers), 'shuffle_seed': seed, 'ordered_centers_sha256': digest(centers),
            'reviewer': 'independent assistant, original adjacent context visible, proposal reasons hidden',
            'terminal_glyphs': dict(Counter(e['terminal_glyph'] for e in vowels['entries']))},
        'expressive': {'accepted': len(evidence['entries']), 'documents': len(per_page),
            'coarse_sites': len({e['source_site_sha256'] for e in evidence['entries']}),
            'forms': {k: {'sentences': len(v), 'coarse_sites': len(set(v))} for k, v in sites.items()},
            'confirmed_upstream_omissions': sum(map(len, located.values())), 'source_groups': len(located),
            'upstream_plus_additions_per_document': dict(sorted(Counter(per_page.values()).items()))}}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('state', type=Path)
    args = parser.parse_args()
    print(json.dumps(check(args.state), ensure_ascii=False, sort_keys=True, indent=2))
