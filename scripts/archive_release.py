"""Publish or restore a frozen selection and the aggregate provenance of its ancestors."""

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import archive_candidate
import archive_checkpoint
import assemble_selection
import external_selection
import selection_manifest as manifest
import source_snapshot as source


FORMAT = 'ja-yomi-private-release-v1'
BUCKET = archive_candidate.BUCKET
HEX = r'[0-9a-f]{64}'
RELEASE_KEY = re.compile(rf'releases/({HEX})/({HEX})/release\.json')
NAMES = {'policy.json', 'base-policy.json', 'freeze.json', 'quality-review.json', 'assembly.json',
         'supplements.json', 'external-selection.json', 'refinement.json', 'inventory.json'}


def _id(value):
    return hashlib.sha256(manifest.canonical(value)).hexdigest()


def _read(path):
    return json.loads(path.read_bytes())


def _validate_metadata(value, *, verified_external=False):
    if isinstance(value, dict):
        for key, item in value.items():
            field = key.lower()
            if field in {'text', 'raw', 'raw_text', 'sentence_text', 'source_text', 'context'} or (
                    field in {'url', 'urls'} and not verified_external):
                raise ValueError(f'Unexpected source content field in release metadata: {key}')
            _validate_metadata(item, verified_external=verified_external)
    elif isinstance(value, list):
        for item in value:
            _validate_metadata(item, verified_external=verified_external)
    elif isinstance(value, str) and not verified_external and re.search(r'https?://', value, re.I):
        raise ValueError('A source URL is not allowed in release metadata')


def _components(final, bases):
    ordered = []
    policies = {}
    for directory in (final, *bases):
        settings = _read(directory / 'policy.json')
        policy = _id(settings)
        if policy in policies:
            raise ValueError('Duplicate policy in supplied lineage')
        policies[policy] = (directory, settings)
    current = _id(_read(final / 'policy.json'))
    while current:
        if current not in policies:
            raise ValueError('Missing or cyclic base policy; provide all ancestors with --base')
        directory, settings = policies.pop(current)
        ordered.append((current, directory, settings))
        current = settings.get('base_policy')
    if policies:
        raise ValueError('Unrelated base policy supplied')
    return ordered


def _check_metadata(policy, metadata, base, is_final):
    settings = metadata['policy.json']
    inventory = metadata['inventory.json']
    if _id(settings) != policy or inventory['policy_sha256'] != policy or inventory['revision'] != source.REVISION:
        raise ValueError('Policy or source revision differs from inventory')
    plan = settings['frame_recipe']
    if plan['revision'] != source.REVISION or plan['catalog_sha256'] != archive_checkpoint.checksum(source.CATALOG):
        raise ValueError('Policy uses an unexpected source catalog')
    if is_final:
        frozen = metadata['freeze.json'].copy()
        expected_review = frozen.pop('review_sha256', None)
        review = metadata.get('quality-review.json')
        if (not review or review.get('decision') != 'accept' or review.get('policy_sha256') != policy
                or frozen != inventory or expected_review != _id(review)):
            raise ValueError('Freeze or review does not match the final inventory')
    if base:
        ancestor = metadata['base-policy.json']
        if ancestor != base['policy.json'] or _id(ancestor) != settings['base_policy']:
            raise ValueError('Embedded base policy differs from the supplied ancestor')
        parent_inventory = base['inventory.json']
        if settings.get('base_inventory_sha256', _id(parent_inventory)) != _id(parent_inventory):
            raise ValueError('Parent inventory differs from the assembly recipe')
    elif 'base_policy' in settings or 'base-policy.json' in metadata:
        raise ValueError('Unexpected base policy')
    if settings.get('method') == 'limit_identical_surfaces':
        assembly = metadata['assembly.json']
        if (not base or assembly['policy_sha256'] != policy or assembly['sentences'] != inventory['sentences']
                or assembly['base_selections'] != base['inventory.json']['sentences']):
            raise ValueError('Assembly totals disagree with the release')
        assemble_selection.verify_line_wrap_binding(settings, base['inventory.json'],
                                                    final_inventory=inventory, assembly=assembly)
    if settings.get('method') in {'refine_guarded', 'precision_refinement'} or 'refinement.json' in metadata:
        detail = metadata.get('refinement.json')
        if not isinstance(detail, dict):
            raise ValueError('Missing refinement completion receipt')
        if (not base or detail['base_policy'] != settings['base_policy'] or detail['policy_sha256'] != policy
                or detail['inventory_sha256'] != _id(inventory)
                or detail['base_inventory_sha256'] != _id(base['inventory.json'])
                or detail['base_sentences'] != base['inventory.json']['sentences']
                or detail['sentences'] != inventory['sentences'] or detail['shards'] != len(inventory['shards'])):
            raise ValueError('Refinement provenance disagrees with inventories')
        for a, b in zip(base['inventory.json']['shards'], inventory['shards'], strict=True):
            if metadata[f"provenance/{b['number']:03d}.json"] != {'base': a, 'refined': b}:
                raise ValueError('Per-shard refinement provenance differs')
    if is_final and 'supplement_sha256' in settings and _id(metadata['supplements.json']) != settings['supplement_sha256']:
        raise ValueError('Final supplementation evidence differs from policy')
    if is_final:
        companion = metadata.get('external-selection.json')
        binding = settings.get('external_selection_sha256')
        if 'external-selection.json' in metadata or 'external_selection_sha256' in settings:
            if not isinstance(companion, dict) or _id(companion) != binding:
                raise ValueError('External selection is missing or differs from the final policy')
            counts = external_selection.verify(companion)
            if (inventory.get('external_sources') != counts['sources'] or inventory.get('external_sentences') != counts['sentences']
                    or inventory.get('total_sentences') != inventory['sentences'] + counts['sentences']):
                raise ValueError('External selection and final inventory counts disagree')
    for name, value in metadata.items():
        # The companion above is bound to the final policy and its individually
        # reviewed works. Their public source and license links travel with the release.
        _validate_metadata(value, verified_external=is_final and name == 'external-selection.json')


def _collect(final, bases):
    if not (final / 'freeze.json').is_file():
        raise ValueError('Final selection must be frozen before release')
    lineage = _components(final, bases)
    output = {}
    for index, (policy, directory, settings) in enumerate(lineage):
        is_final = index == 0
        if is_final:
            inventory = manifest.verify(directory, policy).copy()
            inventory.pop('review_sha256', None)
        else:
            inventory = manifest._inventory(directory, policy, False)
        group = {'policy.json': settings, 'inventory.json': inventory}
        # Ancestors contribute aggregate provenance only. Their supplements or
        # intermediate coordinate lists could point to later-withheld material.
        optional = {'base-policy.json', 'assembly.json', 'refinement.json'}
        if is_final:
            optional.update(('freeze.json', 'supplements.json', 'quality-review.json', 'external-selection.json'))
        for name in optional:
            if (directory / name).is_file():
                group[name] = _read(directory / name)
        if (directory / 'provenance').is_dir():
            for shard in source.shards():
                name = f'provenance/{shard.number:03d}.json'
                group[name] = _read(directory / name)
        output[policy] = group
    for index, (policy, _, settings) in enumerate(lineage):
        _check_metadata(policy, output[policy], output.get(settings.get('base_policy')), index == 0)
    return lineage[0][0], output


def _get(key, path, digest, size, wrangler):
    cmd = [wrangler] if wrangler else ([shutil.which('wrangler')] if shutil.which('wrangler')
                                       else ['npx', '--offline', 'wrangler'])
    subprocess.run([*cmd, 'r2', 'object', 'get', f'{BUCKET}/{key}', '--file', str(path), '--remote'], check=True)
    if (size is not None and path.stat().st_size != size) or archive_checkpoint.checksum(path) != digest:
        raise IOError(f'R2 read-back failed for {path.name}')


def _receipt(obj, prefix, name):
    if (set(obj) != {'bucket', 'key', 'sha256', 'bytes'} or obj['bucket'] != BUCKET
            or not re.fullmatch(HEX, obj['sha256']) or type(obj['bytes']) is not int or obj['bytes'] <= 0
            or obj['key'] != f"{prefix}/{obj['sha256']}/{name}"):
        raise ValueError('Invalid content-addressed object receipt')
    return obj


def _metadata_name(name, *, final):
    if name not in NAMES and not re.fullmatch(r'provenance/[0-9]{3}\.json', name):
        raise ValueError('Invalid release metadata path')
    if not final and name in {'supplements.json', 'quality-review.json', 'freeze.json', 'external-selection.json'}:
        raise ValueError('Unexpected ancestor coordinate or review metadata')


def publish(final, bases=(), *, wrangler=None):
    final = Path(final)
    policy, groups = _collect(final, [Path(p) for p in bases])
    archive = archive_candidate.archive_completed(final, wrangler=wrangler)
    receipts = Path(archive['receipts'])
    freshly_checked = set(archive['new_shards'])
    release = {'format': FORMAT, 'revision': source.REVISION, 'policy_sha256': policy, 'components': {}, 'shards': []}
    with tempfile.TemporaryDirectory(prefix='ja-yomi-release-') as tmp:
        tmp = Path(tmp)
        catalog = {s.number: s for s in source.shards()}
        for shard in groups[policy]['inventory.json']['shards']:
            number, logical = shard['number'], shard['logical_sha256']
            name = f'shard-{number:03d}.sqlite'
            record = _read(receipts / (name + '.receipt.json'))
            prefix = f'candidates/{policy}/shard-{number:03d}/{logical}'
            archive_candidate._checked_receipt(record, {'policy_sha256': policy, 'shard': number,
                                                'logical_sha256': logical}, prefix, final / name)
            obj = record['object']
            # New snapshots were rebuilt from validated coordinates and read back
            # by this call to archive_completed. Re-read every older R2 object.
            if number not in freshly_checked:
                _get(obj['key'], tmp / name, obj['sha256'], obj['bytes'], wrangler)
                source_shard = catalog[number]
                with manifest.ShardManifest(tmp, source_shard, policy, readonly=True) as checkpoint:
                    frame = manifest.expected_frame(groups[policy]['policy.json'], source_shard)
                    if checkpoint.summary(frame=frame) != shard:
                        raise ValueError('Remote shard differs from the frozen selection')
                (tmp / name).unlink()
            release['shards'].append({'number': number, 'logical_sha256': logical, 'object': obj})
        for component, metadata in groups.items():
            for name in metadata:
                _metadata_name(name, final=component == policy)
            path = tmp / 'metadata.json'
            path.write_bytes(manifest.canonical(metadata) + b'\n')
            release['components'][component] = archive_checkpoint.archive(
                path, bucket=BUCKET, prefix=f'release-metadata/{component}', wrangler=wrangler)
        index = tmp / 'release.json'
        index.write_bytes(manifest.canonical(release) + b'\n')
        receipt = archive_checkpoint.archive(index, bucket=BUCKET, prefix=f'releases/{policy}', wrangler=wrangler)
    manifest._publish(receipts / 'release.receipt.json', manifest.canonical(receipt) + b'\n')
    return receipt


def restore(key, destination, *, wrangler=None):
    match = RELEASE_KEY.fullmatch(key)
    if not match:
        raise ValueError('Expected the content-addressed release key from the publication receipt')
    destination = Path(destination).absolute()
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    policy, digest = match.groups()
    with tempfile.TemporaryDirectory(dir=destination.parent, prefix='.ja-yomi-release-') as tmp:
        tmp = Path(tmp)
        _get(key, tmp / 'release.json', digest, None, wrangler)
        release = _read(tmp / 'release.json')
        if (set(release) != {'format', 'revision', 'policy_sha256', 'components', 'shards'}
                or release['format'] != FORMAT or release['revision'] != source.REVISION or release['policy_sha256'] != policy):
            raise ValueError('Unsupported release or incorrect source identity')
        final = tmp / 'selection'
        groups = {}
        for component, obj in release['components'].items():
            if not re.fullmatch(HEX, component):
                raise ValueError('Invalid ancestor policy ID')
            directory = final if component == policy else final / 'bases' / component
            directory.mkdir(parents=True, exist_ok=True)
            _receipt(obj, f'release-metadata/{component}', 'metadata.json')
            packed = tmp / 'metadata.json'
            _get(obj['key'], packed, obj['sha256'], obj['bytes'], wrangler)
            metadata = _read(packed)
            for name, value in metadata.items():
                _metadata_name(name, final=component == policy)
                path = directory / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(manifest.canonical(value) + b'\n')
            groups[component] = metadata
        # Reconstruct lineage from the downloaded policies; reject omissions, cycles and unrelated inputs.
        lineage = _components(final, [final / 'bases' / p for p in groups if p != policy])
        for index, (component, _, settings) in enumerate(lineage):
            _check_metadata(component, groups[component], groups.get(settings.get('base_policy')), index == 0)
        shards = groups[policy]['inventory.json']['shards']
        if [s['number'] for s in shards] != [s.number for s in source.shards()]:
            raise ValueError('Incomplete pinned source coverage')
        for row, expected in zip(release['shards'], shards, strict=True):
            number, logical = expected['number'], expected['logical_sha256']
            if row['number'] != number or row['logical_sha256'] != logical:
                raise ValueError('Unexpected shard ordering or logical hash')
            name = f'shard-{number:03d}.sqlite'
            obj = _receipt(row['object'], f'candidates/{policy}/shard-{number:03d}/{logical}', name)
            _get(obj['key'], final / name, obj['sha256'], obj['bytes'], wrangler)
        manifest.verify(final, policy)
        if destination.exists() or destination.is_symlink():
            raise FileExistsError(destination)
        os.rename(final, destination)
    inventory = groups[policy]['inventory.json']
    counts = {name: inventory[name] for name in ('sentences', 'external_sources', 'external_sentences', 'total_sentences')
              if name in inventory}
    return {'directory': str(destination), 'policy_sha256': policy, **counts}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest='action', required=True)
    put = subs.add_parser('publish')
    put.add_argument('final', type=Path)
    put.add_argument('--base', action='append', default=[], type=Path, help='A complete ancestor directory (repeat for each)')
    get = subs.add_parser('restore')
    get.add_argument('key', help='Exact releases/.../release.json key in a trusted receipt')
    get.add_argument('destination', type=Path, help='A new destination directory')
    for sub in (put, get):
        sub.add_argument('--wrangler')
    args = parser.parse_args()
    result = (publish(args.final, args.base, wrangler=args.wrangler) if args.action == 'publish'
              else restore(args.key, args.destination, wrangler=args.wrangler))
    print(json.dumps(result))


if __name__ == '__main__':
    main()
