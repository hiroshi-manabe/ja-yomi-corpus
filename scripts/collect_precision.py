"""Apply a pinned precision policy to completed upstream shards, preserving their assessed frame."""

import argparse
import hashlib
import json
import time
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
from functools import lru_cache
from itertools import groupby
from pathlib import Path

from projected_parquet import ProjectedShardReader
import selection_manifest as manifest
import source_snapshot as source


def _id(value):
    return hashlib.sha256(manifest.canonical(value)).hexdigest()


def _read(path):
    return json.loads(path.read_bytes())


def _publish(path, value):
    manifest._publish(path, manifest.canonical(value) + b'\n')


@lru_cache(maxsize=1)
def _chooser(recipe_bytes, model_directory):
    import precision_policy
    return precision_policy.load(json.loads(recipe_bytes), model_directory=model_directory)


def checked_entries(reader, group, entries, chooser):
    """Only upstream-selected rows reach the policy. Validate complete source group ordering."""
    wanted = {row: list(items) for row, items in groupby(entries, key=lambda entry: entry.row)}
    kept = []
    visited = 0
    for row, record in reader.rows(group.number, columns=('text', 'url')):
        if row != group.first_row + visited:
            raise ValueError('Unexpected source row order during precision selection')
        visited += 1
        items = wanted.pop(row, None)
        if not items:
            continue
        original = tuple(items)
        try:
            decision = list(chooser.choose(record, items))
        except Exception as exc:
            # Entry.recover and policy errors can contain a private source locator.
            raise ValueError(f'Precision source or policy check failed ({type(exc).__name__})') from None
        chosen = set(decision)
        if not chosen.issubset(original) or len(chosen) != len(decision):
            raise ValueError('Precision policy emitted a new or duplicate occurrence')
        kept.extend(entry for entry in original if entry in chosen)
    if wanted or visited != group.rows:
        raise ValueError('Incomplete source group during precision selection')
    return kept


def _bind_partial(dst, parent_summary):
    # One aggregate parent digest binds partial progress before any groups commit.
    # Archived completed shards already have their final public provenance receipt.
    binding = manifest.canonical({'precision_parent_shard': parent_summary['logical_sha256']})
    with dst.db:
        dst.db.execute('''INSERT OR IGNORE INTO metadata
                          SELECT 2, ? WHERE NOT EXISTS (SELECT 1 FROM groups)''', (binding,))
        if dst.db.execute('SELECT header FROM metadata WHERE id=2').fetchone() != (binding,):
            raise ValueError('Partial precision shard was started against another upstream selection')


def collect_shard(base, destination, setup, policy, shard, model_directory=None, coalesce=True):
    upstream = setup['base_policy']
    frame = manifest.expected_frame(setup, shard)
    name = Path('provenance') / f'{shard.number:03d}.json'
    upstream_receipt = _read(base / name)
    with manifest.ShardManifest(base, shard, upstream, readonly=True) as src:
        parent = src.summary(frame=frame)
        if (set(upstream_receipt) != {'base', 'refined'} or upstream_receipt['refined'] != parent
                or upstream_receipt['base'].get('number') != shard.number):
            raise ValueError('Completed upstream shard differs from its provenance')
        with manifest.ShardManifest(destination, shard, policy) as dst:
            if (destination / name).is_file():
                result = {'base': parent, 'refined': dst.summary(frame=frame)}
                if _read(destination / name) != result:
                    raise ValueError('Completed precision shard differs from its provenance')
                return result
            _bind_partial(dst, parent)
            settings_bytes = manifest.canonical(setup)
            outside = []
            handle = ProjectedShardReader(shard) if coalesce else source.open_shard(shard, read_ahead=0)
            with handle as reader:
                for group, entries, _, disposition in src.blocks(with_disposition=True):
                    if group != reader.groups[group.number]:
                        raise ValueError('Upstream group bounds disagree with pinned source')
                    if disposition == 'outside_frame':
                        outside.append(group)
                    elif not dst.has_group(group, expected='assessed'):
                        kept = []
                        if entries:
                            chooser = _chooser(settings_bytes, model_directory)
                            kept = checked_entries(reader, group, entries, chooser)
                        dst.write_group(group, kept, visited_rows=group.rows)
            dst.mark_outside_frame(outside)
            result = {'base': parent, 'refined': dst.summary(frame=frame)}
            _publish(destination / name, result)
            return result


def _finish(base, destination, setup, policy):
    upstream = setup['base_policy']
    parent = manifest._inventory(base, upstream, False)
    output = manifest._inventory(destination, policy, False)
    parent_hash = _id(parent)
    if (base / 'refinement.json').is_file():
        original = _read(base / 'refinement.json')
        if (original['policy_sha256'] != upstream or original['inventory_sha256'] != parent_hash
                or original['sentences'] != parent['sentences']):
            raise ValueError('Completed upstream inventory differs from its refinement')
    for before, after in zip(parent['shards'], output['shards'], strict=True):
        name = Path('provenance') / f"{before['number']:03d}.json"
        if (_read(destination / name) != {'base': before, 'refined': after}
                or _read(base / name)['refined'] != before):
            raise ValueError('A completed shard changed before final inventory publication')
    result = {'state': 'candidate', 'policy_sha256': policy, 'base_policy': upstream,
              'base_inventory_sha256': parent_hash, 'inventory_sha256': _id(output),
              'base_sentences': parent['sentences'], 'sentences': output['sentences'],
              'shards': len(parent['shards'])}
    _publish(destination / 'refinement.json', result)
    return result


def collect(base, destination, *, workers=2, follow=False, model_directory=None, coalesce=True):
    import precision_policy
    base, destination = Path(base).resolve(), Path(destination).resolve()
    if workers < 1 or base == destination or (destination / 'freeze.json').exists():
        raise ValueError('Use a separate unfrozen destination and at least one worker')
    settings = _read(base / 'policy.json')
    if _id(_read(base / 'base-policy.json')) != settings['base_policy']:
        raise ValueError('Upstream parent policy does not match its own recorded lineage')
    model_directory = Path(model_directory).resolve() if model_directory is not None else None
    setup = precision_policy.recipe(settings, model_directory=model_directory)
    if (setup.get('method') != 'precision_refinement' or setup.get('base_policy') != _id(settings)
            or setup.get('frame_recipe') != settings['frame_recipe']
            or setup.get('supplemental_groups', {}) != settings.get('supplemental_groups', {})):
        raise ValueError('Precision policy must bind the exact upstream policy and preserve its frame')
    policy = manifest.initialize(destination, setup)
    _publish(destination / 'base-policy.json', settings)
    (destination / 'provenance').mkdir(exist_ok=True)
    pending = list(source.shards())
    inflight = {}
    pool = ProcessPoolExecutor(max_workers=workers) if workers > 1 else None

    def record(shard, result):
        print(json.dumps({'shard': shard.number, 'before': result['base']['sentences'],
                          'after': result['refined']['sentences']}), flush=True)

    try:
        while pending or inflight:
            for shard in pending.copy():
                # The upstream writer publishes the receipt atomically, after writing and checking every group.
                if not (base / 'provenance' / f'{shard.number:03d}.json').is_file():
                    continue
                args = (base, destination, setup, policy, shard, model_directory, coalesce)
                pending.remove(shard)
                if pool:
                    inflight[pool.submit(collect_shard, *args)] = shard
                    if len(inflight) == workers:
                        break
                else:
                    record(shard, collect_shard(*args))
            if inflight:
                finished, _ = wait(inflight, return_when=FIRST_COMPLETED)
                for job in finished:
                    record(inflight.pop(job), job.result())
            elif pending:
                if not follow:
                    return {'state': 'candidate', 'policy_sha256': policy, 'remaining_shards': len(pending)}
                time.sleep(20)
    finally:
        if pool:
            pool.shutdown(wait=True, cancel_futures=True)
    return _finish(base, destination, setup, policy)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('base', type=Path)
    parser.add_argument('destination', type=Path)
    parser.add_argument('--workers', type=int, default=2)
    parser.add_argument('--follow', action='store_true', help='Wait for the upstream checked shard receipts')
    parser.add_argument('--model-directory', type=Path, help='Local model directory required by the precision policy')
    parser.add_argument('--coalesce', action=argparse.BooleanOptionalAction, default=True,
                        help='Combine nearby projected columns in a bounded request (default enabled)')
    args = parser.parse_args()
    print(json.dumps(collect(args.base, args.destination, workers=args.workers, follow=args.follow,
                             model_directory=args.model_directory, coalesce=args.coalesce)))


if __name__ == '__main__':
    main()
