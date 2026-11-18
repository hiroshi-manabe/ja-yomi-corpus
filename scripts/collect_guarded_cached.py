"""Resume the original guarded selection with per-document evidence reuse in its private worker processes."""

import argparse
import hashlib
import json
import sys
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

from benchmark_guarded_cache import FRAME_SEED, POLICY, load_rules


def install_worker(rules_directory):
    # This worker is dedicated to one frozen rule revision. Other processes and
    # separately running selectors continue to use their own original modules.
    sys.path.insert(0, rules_directory)
    import body_length
    from guarded_evidence_cache import make_evaluator
    body_length.evaluate_document = make_evaluator()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--rules-dir', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True, help='The existing guarded candidate or a fresh output')
    parser.add_argument('--shards', help='Half-open source range FIRST:LAST (default all shards)')
    parser.add_argument('--limit-per-shard', type=int)
    parser.add_argument('--workers', type=int, default=4)
    args = parser.parse_args()
    if args.workers < 1 or (args.limit_per_shard is not None and args.limit_per_shard < 1):
        parser.error('Worker and group limits must be positive')
    rules = args.rules_dir.resolve()
    load_rules(rules)
    import collect_selection as collect
    import selection_manifest as manifest
    import source_snapshot as source
    output = args.output.resolve()
    if (output / 'freeze.json').exists():
        raise ValueError('The destination is already frozen')
    frame = collect._sampling_plan(FRAME_SEED, 64)
    identity = hashlib.sha256(manifest.canonical(frame)).hexdigest()
    recipe = collect._selection_recipe(output.parent, identity, 'guarded', 'none', None, frame, 3, collect.SAMPLE_SEED)
    if hashlib.sha256(manifest.canonical(recipe)).hexdigest() != POLICY:
        raise ValueError('The runtime does not reproduce the declared 5d67c86 policy; check Python and Unicode versions')
    catalog = source.shards()
    indices = collect._shard_range(args.shards, len(catalog))
    policy = manifest.initialize(output, recipe)
    print(json.dumps({'policy_sha256': policy, 'method': 'guarded', 'execution': 'document-scoped reuse'}), flush=True)
    with ProcessPoolExecutor(max_workers=args.workers, initializer=install_worker, initargs=(str(rules),)) as workers:
        jobs = []
        for i in indices:
            shard = catalog[i]
            frame_numbers = collect.frame_groups(shard, FRAME_SEED, 64)
            jobs.append(workers.submit(collect.select_shard, output.parent, output, shard, identity, policy,
                                       'guarded', frame_numbers, 'none', args.limit_per_shard, None, 3, collect.SAMPLE_SEED))
        for job in as_completed(jobs):
            print(json.dumps(job.result()), flush=True)
    print(json.dumps(manifest.candidate_status(output)), flush=True)


if __name__ == '__main__':
    main()
