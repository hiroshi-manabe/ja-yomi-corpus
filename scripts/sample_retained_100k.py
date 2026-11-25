"""Select 100,000 original sentences using the quality-only policy on a fixed 240-group frame."""

import argparse
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import random
import tempfile

import assemble_selection as assembly
import coverage_final
from local_data import data_root
from projected_parquet import ProjectedShardReader
import selection_manifest as manifest
import source_snapshot as source

ROOT = Path(__file__).resolve().parents[1]
STATE = data_root()
FRAME = ROOT / 'docs/retained-100000-frame.json'
FRAME_BYTES_SHA = '20a61078aafd5e77e1c76bfe0fcb28153b84d446ddd8ec211187ef0e8ed2c0df'
FRAME_SEED, DRAW_SEED = 20261120241, 20261120242
TARGET = 100_000
SELECTOR = None


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def read_frame():
    """Read only the already-published geometry, never the old eligibility decisions."""
    raw = FRAME.read_bytes()
    require(hashlib.sha256(raw).hexdigest() == FRAME_BYTES_SHA, 'Pinned source frame changed')
    ref = json.loads(raw)
    require((ref['fineweb_revision'], ref['frame_seed'], ref['draw_seed']) ==
            (source.REVISION, FRAME_SEED, DRAW_SEED), 'Source or draw seed changed')
    plan = [(n, tuple(gs)) for n, gs in ref['shard_groups']]
    require([n for n, _ in plan] == list(range(105)) and sum(len(gs) for _, gs in plan) == 240,
            'Unexpected frame geometry')
    return plan


def private_directory(path):
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    require(not path.is_symlink() and path.is_dir() and path.stat().st_uid == os.getuid()
            and path.stat().st_mode & 0o077 == 0, 'Private directory must be owned by the user and mode 0700')


def group_file(directory, number, gid):
    return directory / f'{number:03d}-{gid:04d}.arrow'


def group_header(path, shard, gid):
    receipt = json.loads(path.with_suffix('.json').read_bytes())
    require(set(receipt) == {'revision', 'shard_sha256', 'group', 'rows', 'first_row', 'ipc_sha256'}
            and (receipt['revision'], receipt['shard_sha256'], receipt['group']) ==
            (source.REVISION, shard.sha256, gid), 'Cached source has different provenance')
    require(receipt['rows'] == 1000 and shard.first_row <= receipt['first_row'] <
            receipt['first_row'] + receipt['rows'] <= shard.first_row + shard.rows,
            'Invalid cached source geometry')
    require(not path.is_symlink() and path.stat().st_mode & 0o777 == 0o600,
            'Cached source must remain private')
    return receipt


def stage_shard(task):
    import pyarrow as pa
    import pyarrow.ipc as ipc

    directory, n, groups = task
    shard = source.shards()[n]
    todo = [g for g in groups if not group_file(directory, n, g).with_suffix('.json').exists()]
    if not todo:
        return 0
    with ProjectedShardReader(shard) as reader:
        for gid in todo:
            group = reader.groups[gid]
            texts, urls = [], []
            for row, item in reader.rows(gid, columns=('text', 'url')):
                require(row == group.first_row + len(texts), 'Unexpected projected source row order')
                texts.append(item['text'])
                urls.append(item['url'])
            require(len(texts) == group.rows == 1000, 'Incomplete projected source group')
            buffer = pa.BufferOutputStream()
            table = pa.table({'text': texts, 'url': urls})
            with ipc.new_file(buffer, table.schema, options=ipc.IpcWriteOptions(compression='zstd')) as writer:
                writer.write_table(table)
            raw = buffer.getvalue().to_pybytes()
            path = group_file(directory, n, gid)
            manifest._publish(path, raw)
            header = {'revision': source.REVISION, 'shard_sha256': shard.sha256, 'group': gid,
                      'rows': group.rows, 'first_row': group.first_row, 'ipc_sha256': hashlib.sha256(raw).hexdigest()}
            manifest._publish(path.with_suffix('.json'), manifest.canonical(header) + b'\n')
        return reader.source.bytes_received


def read_group(directory, n, gid):
    """Read at most one checked, owner-only source group; each row yields (global row number, record)."""
    import pyarrow as pa
    import pyarrow.ipc as ipc

    shard = source.shards()[n]
    path = group_file(directory, n, gid)
    header = group_header(path, shard, gid)
    raw = path.read_bytes()
    require(hashlib.sha256(raw).hexdigest() == header['ipc_sha256'], 'Source cache checksum mismatch')
    with ipc.open_file(pa.BufferReader(raw)) as reader:
        table = reader.read_all()
    require(table.column_names == ['text', 'url'] and table.num_rows == header['rows'],
            'Cached source contents differ from their geometry')
    row = header['first_row']
    for batch in table.to_batches(max_chunksize=64):
        for record in batch.to_pylist():
            yield row, record
            row += 1


def stage(plan, directory, downloads):
    private_directory(directory)
    with ThreadPoolExecutor(max_workers=downloads) as pool:
        transferred = sum(pool.map(stage_shard, ((directory, n, gs) for n, gs in plan)))
    print(json.dumps({'staged_groups': 240, 'source_pages': 240000, 'range_bytes_this_run': transferred}), flush=True)
    return transferred


def fingerprint(value):
    return hashlib.sha256(manifest.canonical(value)).hexdigest()


def campaign_sources(directory):
    """Fetch the six reference pages only once, outside the worker pool."""
    from campaign_matcher import REFERENCES
    from semantic_spam_study import load_sources
    path = directory / 'campaign-references.json'
    if not path.exists():
        references = sorted(load_sources(REFERENCES).items())
        manifest._publish(path, manifest.canonical(references) + b'\n')
    require(not path.is_symlink() and path.stat().st_mode & 0o777 == 0o600, 'Expected a private reference cache')
    return dict(json.loads(path.read_bytes()))


def initialize_worker(models, policy_sha, references):
    global SELECTOR
    import quality_policy
    require(fingerprint(quality_policy.recipe()) == policy_sha, 'Model worker has a different quality recipe')
    SELECTOR = quality_policy.load_quality_selector(models, campaign_references=references)


def assess_group(task):
    """Write only native selected span fingerprints to the reusable, source-bound private checkpoint."""
    import base64
    directory, number, gid, policy = task
    shard = source.shards()[number]
    header = group_header(group_file(directory, number, gid), shard, gid)
    group = source.Group(gid, header['first_row'], header['rows'])
    checkpoint = directory / 'quality' / policy / f'{number:03d}-{gid:04d}.json'
    binding = {'policy_sha256': policy, 'source_header_sha256': fingerprint(header)}
    if checkpoint.exists():
        saved = json.loads(checkpoint.read_bytes())
        require(saved['binding'] == binding and saved['sha256'] == fingerprint(saved['result']),
                'Cached quality results do not match this source, algorithm or payload')
        result = saved['result']
    else:
        counts = Counter()
        entries = []
        for row, record in read_group(directory, number, gid):
            result_entries = SELECTOR.candidates(record, row, counts=counts)
            for e in result_entries:
                value = e.recover(record['text'])
                require(e.row == row and value.splitlines() == [value], 'Not a single numbered source sentence')
                entries.append(e)
        encoded, count = manifest._encode(group, entries)
        result = {'n': count, 'counts': dict(counts), 'entries': base64.b64encode(encoded).decode('ascii')}
        manifest._publish(checkpoint, manifest.canonical(
            {'binding': binding, 'result': result, 'sha256': fingerprint(result)}) + b'\n')
    entries = list(manifest._ordered(group, manifest._decode(group, base64.b64decode(result['entries'], validate=True))))
    require(len(entries) == result['n'], 'Quality checkpoint count mismatch')
    return number, gid, entries, result['counts']


def cap_and_sample(directory, groups):
    from quality_policy import document_exclusions
    """Apply the three-occurrence context cap across the frame; sample uniformly without replacement."""
    by_surface = defaultdict(list)
    entries = {}
    for candidates in groups.values():
        for e in candidates:
            coord = assembly._coordinate(e)
            require(coord not in entries, 'Duplicate occurrence in candidate frame')
            entries[coord] = e
            by_surface[e.digest].append(coord)
    capped = []
    for coords in by_surface.values():
        capped.extend(assembly._select_contexts(coords, set(), 3, assembly.SEED) if len(coords) > 3 else coords)
    by_row = defaultdict(list)
    for coord in capped:
        entry = entries[coord]
        by_row[entry.row].append(entry)

    def selected_texts():
        for number, gid in sorted(groups):
            for row, record in read_group(directory, number, gid):
                for entry in by_row.pop(row, ()):
                    yield row, entry.recover(record['text'])
        require(not by_row, 'A selected document is missing from the source frame')

    repeated, below_minimum = document_exclusions(selected_texts())
    per_stage = {
        'identical_surface_cap': len(entries) - len(capped),
        'japanese_repeat_document': sum(entries[c].row in repeated for c in capped),
        'document_minimum': sum(entries[c].row in below_minimum for c in capped),
    }
    excluded = repeated | below_minimum
    retained = [coord for coord in capped if entries[coord].row not in excluded]
    require(len(retained) >= TARGET, 'Frame does not contain enough selected occurrences')
    chosen = random.Random(DRAW_SEED).sample(sorted(retained), TARGET)
    return [entries[c] for c in chosen], len(entries), len(retained), per_stage


def recover_draw(directory, groups, chosen, lexical):
    """Resolve exact centers and hosts only after selection; optionally count literal terms in every page."""
    selected_rows = defaultdict(list)
    for position, e in enumerate(chosen):
        selected_rows[e.row].append((position, e))
    lines = [None] * len(chosen)
    sites = set()
    scan = None
    if lexical:
        from sample_lexical_presence import Scan
        scan = Scan(lexical)
    for number, gid in sorted(groups):
        for row, record in read_group(directory, number, gid):
            if scan is not None:
                scan.observe_raw(record['text'])
            for i, e in selected_rows.pop(row, ()):
                lines[i] = e.recover(record['text'])
                sites.add(coverage_final.site_hash(record['url']))
    require(not selected_rows and all(s is not None and s.splitlines() == [s] for s in lines),
            'A chosen original sentence is missing or breaks the output format')
    return lines, sites - {None}, scan


def draw(args, plan, directory):
    import quality_policy
    import time
    from datetime import timedelta

    private_directory(args.output.parent)
    require(not args.output.is_symlink(), 'Refusing a symbolic-link output')
    recipe = quality_policy.recipe()
    policy = fingerprint(recipe)
    private_directory(directory / 'quality' / policy)
    counts, by_group = Counter(), {}
    jobs = [(directory, n, g, policy) for n, gs in plan for g in gs]
    started = time.monotonic()
    with ProcessPoolExecutor(max_workers=args.workers, initializer=initialize_worker,
                             initargs=(args.models, policy, campaign_sources(directory))) as workers:
        for n, gid, entries, per_stage in workers.map(assess_group, jobs):
            by_group[n, gid] = entries
            counts.update(per_stage)
            done = len(by_group)
            if done == 1 or done % 10 == 0:
                print(json.dumps({'assessed_groups': done, 'elapsed': str(timedelta(seconds=int(time.monotonic()-started)))}),
                      flush=True)
    chosen, candidates, eligible, final_stage = cap_and_sample(directory, by_group)
    unknown = set(counts) - {'fragments', *quality_policy.STAGES}
    require(not unknown and counts['fragments'] == candidates + sum(counts[stage] for stage in quality_policy.STAGES),
            'Quality stage counts do not account for every original source fragment')
    lines, sites, scan = recover_draw(directory, by_group, chosen, args.lexical)
    binary = ''.join(f'{n}\t{s}\n' for n, s in enumerate(lines, 1)).encode('utf-8')
    manifest._publish(args.output, binary)
    require(args.output.stat().st_mode & 0o777 == 0o600 and
            hashlib.sha256(args.output.read_bytes()).hexdigest() == hashlib.sha256(binary).hexdigest(),
            'Output permissions or checksums differ')
    surfaces = Counter(e.digest for e in chosen)
    require(max(surfaces.values()) <= 3, 'Duplicate limit violated')
    catalog = source.shards()
    tables = {(n,g): group_header(group_file(directory,n,g), catalog[n],g)
              for n, gs in plan for g in gs}
    receipt = {'format': 'ja-yomi-local-retained-sample-v2', 'fineweb_revision': source.REVISION,
               'historical_frame_sha256': FRAME_BYTES_SHA, 'frame_seed': FRAME_SEED, 'draw_seed': DRAW_SEED,
               'shards': len(plan), 'groups': len(by_group), 'shard_groups': [[n,list(gs)] for n,gs in plan],
               'batch_verbatim_cap': 3, 'quality_policy': recipe, 'quality_policy_sha256': policy,
               'counts': {'pages': sum(h['rows'] for h in tables.values()),
                          'quality_candidates': candidates, 'batch_cap_removed': final_stage['identical_surface_cap'],
                          'document_filters_removed': final_stage['japanese_repeat_document'] + final_stage['document_minimum'],
                          'eligible_for_draw': eligible, 'not_drawn': eligible-TARGET},
               'per_stage': {**counts, **final_stage}, 'written_sentences': len(chosen), 'written_pages': len({e.row for e in chosen}),
               'written_grouped_sites': len(sites), 'written_distinct_surfaces': len(surfaces),
               'written_bytes': len(binary), 'text_file_sha256': hashlib.sha256(binary).hexdigest(),
               'ordered_occurrences_sha256': hashlib.sha256(b''.join(
                   assembly.PACK.pack(e.digest,e.row,e.start,e.end) for e in chosen)).hexdigest(),
               'draw': 'Python 3.11 Random.sample from sorted eligible (global row, start, end) occurrences; sample order',
               'text_format': 'UTF-8 with LF; decimal ordinal, tab, exact original sentence, LF'}
    manifest._publish(args.receipt, manifest.canonical(receipt) + b'\n')
    if scan is not None:
        from sample_lexical_presence import merge
        result = merge([scan.summary()], ((e.row, t) for e,t in zip(chosen,lines,strict=True)), path=args.lexical)
        manifest._publish(args.lexical_output, manifest.canonical(result) + b'\n')
    print(json.dumps({k:receipt[k] for k in ('written_sentences','written_pages','written_grouped_sites','text_file_sha256')}),
          flush=True)


def run(args, directory):
    plan = read_frame()
    if args.plan_only:
        print(json.dumps({'shards': 105, 'groups': 240, 'pages': 240000}), flush=True)
        return
    stage(plan, directory, args.downloads)
    if args.stage_only:
        return
    draw(args, plan, directory)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--models', type=Path, default=STATE / 'models')
    p.add_argument('--output', type=Path, default=STATE / 'local-sample/retained-100000-v2.txt')
    p.add_argument('--receipt', type=Path, default=ROOT / 'docs/retained-100000-v2-frame.json')
    p.add_argument('--workers', type=int, choices=range(1, 9), default=4)
    p.add_argument('--downloads', type=int, choices=range(1, 7), default=4)
    p.add_argument('--cache', type=Path, help='Optional reusable owner-only source cache; otherwise deleted at exit')
    mode = p.add_mutually_exclusive_group()
    mode.add_argument('--stage-only', action='store_true')
    mode.add_argument('--plan-only', action='store_true')
    p.add_argument('--lexical', type=Path, help='Optional BCCWJ aggregate reference for literal coverage')
    p.add_argument('--lexical-output', type=Path, help='Output for the optional aggregate literal counts')
    args = p.parse_args()
    if bool(args.lexical) != bool(args.lexical_output):
        p.error('--lexical and --lexical-output are required together')
    if args.stage_only and not args.cache:
        p.error('--stage-only requires a private --cache')
    if args.cache is None:
        with tempfile.TemporaryDirectory(prefix='ja-yomi-retained-100k-') as tmp:
            run(args, Path(tmp))
    else:
        run(args, args.cache)


if __name__ == '__main__':
    os.umask(0o077)
    main()
