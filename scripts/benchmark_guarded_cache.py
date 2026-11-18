"""Compare every output mask of the archived body rules before timing identical evidence reuse."""

import argparse
import hashlib
import json
import random
import sqlite3
from contextlib import closing
import subprocess
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

REVISION = '5d67c860405d6630a9f5aa07cf94f5239a65ff80'
POLICY = '0ba57edd3cd41e23d5c22c6afd62268532e8c952ed8ded0c1aa961cca3343d81'
FRAME_SEED = 2026111917
DRAW_SEED = 20261119471
SCRIPTS = Path(__file__).resolve().parent


def load_rules(directory):
    # Resolve every rule dependency from the requested immutable checkout.
    for name in ('body_length', 'body_coherence', 'body_selection', 'body_recovery', 'collect_selection',
                 'privacy_screen', 'privacy_context', 'keyword_risk', 'passage_methods', 'strict_selection',
                 'fineweb_pilot', 'prose_passages', 'kanji_pair_pilot', 'selection_manifest', 'source_snapshot'):
        expected = subprocess.check_output(['git', 'show', f'{REVISION}:scripts/{name}.py'], cwd=SCRIPTS.parent)
        if (directory / f'{name}.py').read_bytes() != expected:
            raise ValueError(f'Use archived {REVISION[:7]} rules: {name}.py differs')
    sys.path.insert(0, str(directory.resolve()))


def draw(source, collect):
    rng = random.Random(DRAW_SEED)
    shards = source.shards()
    groups = []
    for k in range(4):
        shard = rng.choice(shards[k * len(shards) // 4:(k + 1) * len(shards) // 4])
        number = rng.choice(list(collect.frame_groups(shard, FRAME_SEED, 64)))
        groups.append((shard, number))
    return groups


def fetch_group(source, shard, number):
    started = time.monotonic()
    with source.open_shard(shard, read_ahead=0) as reader:
        group = reader.groups[number]
        rows = list(reader.rows(number, columns=('text', 'url')))
        if [r for r, _ in rows] != list(range(group.first_row, group.first_row + group.rows)):
            raise ValueError('Missing source rows')
    return shard.number, number, rows, round(time.monotonic() - started, 2)


def compare_group(group, original, cached, collect, manifest):
    shard, number, rows, elapsed_io = group
    cpu, elapsed = Counter(), Counter()
    counts = Counter()
    entries_for_group = []
    selection = hashlib.sha256()
    all_masks = hashlib.sha256()
    methods = [('original', original), ('cached', cached)]
    for index, (row, record) in enumerate(rows):
        text = record['text']
        output = {}
        for name, fn in (methods if index % 2 == 0 else reversed(methods)):
            started, started_cpu = time.monotonic_ns(), time.process_time_ns()
            output[name] = fn(text)
            cpu[name] += time.process_time_ns() - started_cpu
            elapsed[name] += time.monotonic_ns() - started
        if output['original'] != output['cached']:
            raise ValueError('A complete fragment sequence or output mask differs')
        parts, masks = output['original']
        spans = [(parts[i].start, parts[i].end) for i in sorted(masks['guarded'])]
        chosen = collect._cap_spans(row, spans, 3, collect.SAMPLE_SEED)
        entries = [[start, end, manifest.text_digest(text[start:end]).hex()] for start, end in chosen]
        entries_for_group.extend(manifest.Entry(row, start, end, bytes.fromhex(digest))
                                 for start, end, digest in entries)
        selection.update(manifest.canonical([row, entries]) + b'\n')
        all_masks.update(manifest.canonical([row, [(p.start, p.end) for p in parts],
                                                 {k: sorted(v) for k, v in masks.items()}]) + b'\n')
        counts.update(documents=1, fragments=len(parts), eligible=len(spans), selected=len(entries))
    geometry = manifest.source.Group(number, rows[0][0], len(rows))
    payload, count = manifest._encode(geometry, entries_for_group)
    if count != counts['selected']:
        raise ValueError('Shard writer count disagrees with capped membership')
    return {'shard': shard, 'group': number, 'counts': dict(counts),
            'group_payload_sha256': hashlib.sha256(payload).hexdigest(), 'source_seconds': elapsed_io,
            'cpu_seconds': [round(cpu[k] / 1e9, 3) for k, _ in methods],
            'wall_seconds': [round(elapsed[k] / 1e9, 3) for k, _ in methods],
            'masks_sha256': all_masks.hexdigest(), 'selection_sha256': selection.hexdigest()}


def check_published_groups(reports, directory, manifest):
    settings = json.loads((directory / 'policy.json').read_bytes())
    if hashlib.sha256(manifest.canonical(settings)).hexdigest() != POLICY:
        raise ValueError('Wrong upstream policy for the replay comparison')
    found = []
    for result in reports:
        path = directory / f"shard-{result['shard']:03d}.sqlite"
        if not path.exists():
            continue
        with closing(sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True)) as db:
            record = db.execute('SELECT rows,selections,digest,disposition FROM groups WHERE group_id=?',
                                (result['group'],)).fetchone()
        if record is None:
            continue
        if record != (result['counts']['documents'], result['counts']['selected'],
                      bytes.fromhex(result['group_payload_sha256']), 'assessed'):
            raise ValueError('Saved upstream checkpoint differs from the independent replay')
        found.append(result['shard'])
    return found


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--rules-dir', type=Path, required=True, help='scripts/ in the archived 5d67c86 checkout')
    parser.add_argument('--check-existing', type=Path, help='Compare completed groups in a read-only upstream candidate')
    args = parser.parse_args()
    load_rules(args.rules_dir)
    import body_length
    import collect_selection as collect
    import guarded_evidence_cache
    import selection_manifest as manifest
    import source_snapshot as source

    with ThreadPoolExecutor(4) as pool:
        loaded = list(pool.map(lambda loc: fetch_group(source, *loc), draw(source, collect)))
    cached = guarded_evidence_cache.make_evaluator()
    result = [compare_group(row_group, body_length.evaluate_document, cached, collect, manifest)
              for row_group in loaded]
    output = {'revision': REVISION, 'draw_seed': DRAW_SEED, 'groups': result}
    if args.check_existing:
        output['upstream_replayed_shards'] = check_published_groups(result, args.check_existing, manifest)
    print(json.dumps(output, indent=2))


if __name__ == '__main__':
    main()
