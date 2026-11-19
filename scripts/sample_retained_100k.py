"""Recover a fixed multi-shard sample of 100,000 display-safe FineWeb2 sentences."""

import argparse
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import random

import assemble_selection as assembly
import audit_final_selection as audit
import collect_selection
import compare_precision_coverage as matched
import coverage_final as coverage
import filter_sample_display as display
import line_wrap_mask as boundary
import locality_mask
import precision_policy
from projected_parquet import ProjectedShardReader
import selection_manifest as manifest
import source_snapshot as source
import tutoring_reuse

ROOT = Path(__file__).resolve().parents[1]
STATE = Path.home() / 'Library/Application Support/ja-yomi-corpus'
FRAME_SEED, DRAW_SEED = 20261120241, 20261120242
PREFIX, INITIAL_GROUPS, TARGET = 105, 240, 100_000
OMISSIONS_SHA = '3efd9cb64be825171372023531c62a1b817fe768de1114af605a7f97295ba049'
# The previous 11,695-sentence comparison (24 entire row groups).
PRIOR = {6: (27, 2595), 16: (1560, 2348), 26: (579, 1989), 34: (343, 1732),
         35: (1734, 2295), 51: (410, 799), 55: (1264, 2405), 61: (1622, 2141),
         76: (1901, 1963), 81: (1259, 1564), 89: (1408, 1701), 99: (2075, 2688)}
STAGES = ('q5', 'boundary_removed', 'locality_removed', 'reviewed_removed',
          'passed_masks', 'batch_cap_removed', 'display_page_removed',
          'display_window_removed', 'display_line_removed', 'eligible_for_draw')


def require(check, message):
    if not check:
        raise ValueError(message)


def fp(value):
    return hashlib.sha256(manifest.canonical(value)).hexdigest()


def q5_path(state):
    return state / 'candidate-05-precision' / 'candidates'


def choose_frame(state):
    """Use metadata alone: two random groups per shard plus 30 assigned by seeded shard order."""
    q5 = q5_path(state)
    settings, policy = audit.policy(q5)
    require(policy == boundary.Q5, 'Unexpected Q5 ancestry')
    rep = json.loads((ROOT / 'docs/representative-filter-sample.json').read_bytes())
    require(fp(rep) == 'f61517195e30bf79a1b64ed0375e9d2e845802ec2eabc690bf31209438ff3e34',
            'Unexpected previous 56-example panel')
    extra = random.Random(FRAME_SEED).sample(range(PREFIX), INITIAL_GROUPS - 2 * PREFIX)
    plan = []
    for shard in source.shards()[:PREFIX]:
        n = shard.number
        used = {g for s, g in rep['source_groups'] if s == n} | set(PRIOR.get(n, ()))
        if n == 0:
            used.update((0, 1, 2))  # Previous 1,000 sentences came from the first 2,019 source rows.
        used.update(audit.frame_group(shard, settings, **kind)[0]
                    for kind in ({}, {'prospective': True}, {'final': True}))
        used.update((audit.register_group(shard)[0], matched.group_number(shard, settings)))
        used.update(collect_selection.frame_groups(shard, 2026111917, 1000000))
        available = sorted(manifest.expected_frame(settings, shard) - used)
        rng = random.Random(f'retained-100k:{source.REVISION}:{FRAME_SEED}:{n}')
        groups = sorted(rng.sample(available, 2 + (n in extra)))
        with manifest.ShardManifest(q5, shard, policy, readonly=True) as saved:
            for g in groups:
                if saved.db.execute('SELECT disposition FROM groups WHERE group_id=?', (g,)).fetchone() != ('assessed',):
                    raise ValueError('Frame contains an incomplete group')
            counts = [saved.db.execute('SELECT selections FROM groups WHERE group_id=?', (g,)).fetchone()[0]
                      for g in groups]
        plan.append((n, tuple(groups), sum(counts)))
    require(sum(c for _, _, c in plan) >= TARGET * 1.08, 'Insufficient inventory margin; stop before source reads')
    return plan


def capture_shard(task):
    state, number, groups, expected_count, lexical = task
    shard = source.shards()[number]
    q5 = q5_path(state)
    masks = state / 'release-candidate-02' / 'line-wrap-masks'
    omissions = json.loads((ROOT / 'docs/reviewed-malformed-omissions.json').read_bytes())
    require(fp(omissions) == OMISSIONS_SHA, 'Unexpected reviewed omissions')
    banned = assembly._reviewed_targets(omissions, boundary.Q5)
    registry = tutoring_reuse.load_registry()
    require(hashlib.sha256(tutoring_reuse.REGISTRY.read_bytes()).hexdigest() == locality_mask.REGISTRY_SHA,
            'Unexpected exact locality registry')
    gate = precision_policy.PrecisionPolicy(None)
    scanner = None
    if lexical:
        from sample_lexical_presence import Scan
        scanner = Scan(lexical)
    measured = Counter()
    items = []
    with (manifest.ShardManifest(q5, shard, boundary.Q5, readonly=True) as saved,
          boundary.open_shard(masks, q5, shard, boundary.Q5) as mask,
          ProjectedShardReader(shard) as reader):
        for gid in groups:
            group, upstream = audit.block(saved, gid)
            require(group == reader.groups[gid], 'Pinned source and stored geometry differ')
            kept = mask.for_group(group, upstream)
            measured.update(q5=len(upstream), boundary_removed=len(upstream) - len(kept), pages=group.rows)
            by_row = defaultdict(list)
            for e in kept:
                by_row[e.row].append(e)
            for row, record in reader.rows(gid, columns=('text', 'url')):
                text = record['text']
                if scanner is not None:
                    scanner.observe_raw(text)
                entries = by_row.pop(row, ())
                if not entries:
                    continue
                local = tutoring_reuse.matched_spans(record, registry)
                remaining = []
                for entry in entries:
                    entry.recover(text)
                    if (entry.start, entry.end) in local:
                        measured['locality_removed'] += 1
                    elif entry.digest in banned and hashlib.sha256(entry.sentence_id.encode()).hexdigest() in banned[entry.digest]:
                        measured['reviewed_removed'] += 1
                    else:
                        remaining.append(entry)
                if not remaining:
                    continue
                parts, hidden = audit.evidence(record)
                public_page = display.page_is_displayable(record, hidden, gate)
                positions = {(p.start, p.end): i for i, p in enumerate(parts)} if public_page else {}
                site = coverage.site_hash(record['url']) if public_page else None
                for entry in remaining:
                    coord = assembly._coordinate(entry)
                    value, outcome = None, 'display_page_removed'
                    if public_page:
                        index = positions[(entry.start, entry.end)]
                        center = entry.recover(text)
                        require(center == parts[index].text, 'Recovered center changed')
                        if not display.window_is_displayable(parts, index):
                            outcome = 'display_window_removed'
                        elif center.splitlines() != [center]:
                            outcome = 'display_line_removed'
                        else:
                            value, outcome = center, 'eligible_for_draw'
                    items.append((coord, entry.digest, site, value, outcome))
            require(not by_row, 'Pinned source is missing selected rows')
        total_bytes = reader.source.bytes_received
        binding = mask.receipt['root_sha256']
    require(measured['q5'] == expected_count, 'Stored inventory changed after planning')
    measured['passed_masks'] = len(items)
    return number, measured, items, total_bytes, binding, scanner.summary() if scanner is not None else None


def collect(args):
    plan = choose_frame(args.state)
    print(json.dumps({'groups': sum(len(gs) for _, gs, _ in plan), 'shards': len(plan),
                      'q5_centers_before_download': sum(c for _, _, c in plan)}), flush=True)
    if args.plan_only:
        return
    counts = Counter({name: 0 for name in STAGES})
    raw_summaries = []
    by_surface = defaultdict(list)
    details = {}
    roots = []
    received = 0
    with ProcessPoolExecutor(max_workers=args.workers) as executor:
        for number, stats, items, size, binding, raw in executor.map(capture_shard,
                ((args.state, n, gs, c, args.lexical) for n, gs, c in plan)):
            counts.update(stats)
            received += size
            roots.append([number, binding])
            if raw is not None:
                raw_summaries.append(raw)
            for coordinate, digest, site, value, outcome in items:
                by_surface[digest].append(coordinate)
                details[coordinate] = (digest, site, value, outcome)
            if (number + 1) % 10 == 0 or number + 1 == PREFIX:
                print(json.dumps({'shards_done': number + 1, 'verified_range_bytes': received}), flush=True)
    eligible = []
    for coords in by_surface.values():
        chosen = assembly._select_contexts(coords, set(), 3, assembly.SEED) if len(coords) > 3 else coords
        counts['batch_cap_removed'] += len(coords) - len(chosen)
        for key in chosen:
            counts[details[key][3]] += 1
            if details[key][3] == 'eligible_for_draw':
                eligible.append(key)
    require(counts['q5'] - counts['boundary_removed'] - counts['locality_removed'] - counts['reviewed_removed']
            == counts['passed_masks'] == sum(counts[k] for k in STAGES[5:]), 'Stage totals do not reconcile')
    require(len(eligible) >= TARGET, 'Eligible frame smaller than the declared draw')
    selected = random.Random(DRAW_SEED).sample(sorted(eligible), TARGET)
    binary = ''.join(f'{serial}\t{details[k][2]}\n' for serial, k in enumerate(selected, 1)).encode('utf-8')
    directory = args.output.parent
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    require(not directory.is_symlink() and directory.stat().st_mode & 0o077 == 0,
            'Sentence output needs an owner-only directory')
    manifest._publish(args.output, binary)
    require(not args.output.is_symlink() and args.output.stat().st_mode & 0o777 == 0o600,
            'Sentence output needs owner-only read/write permissions')
    require(hashlib.sha256(args.output.read_bytes()).digest() == hashlib.sha256(binary).digest(),
            'Numbered output differs after writing')
    selected_counts = Counter(details[k][0] for k in selected)
    require(max(selected_counts.values()) <= 3, 'Per-surface cap violated')
    receipt = {'format': 'ja-yomi-local-retained-sample-v1', 'fineweb_revision': source.REVISION,
               'q5_policy_sha256': boundary.Q5, 'line_wrap_profile_sha256': fp(boundary.profile()),
               'line_wrap_shard_roots_sha256': fp(roots), 'locality_registry_sha256': locality_mask.REGISTRY_SHA,
               'reviewed_omissions_sha256': OMISSIONS_SHA, 'shards': PREFIX, 'groups': INITIAL_GROUPS,
               'shard_groups': [[n, list(gs)] for n, gs, _ in plan],
               'frame_seed': FRAME_SEED, 'draw_seed': DRAW_SEED, 'batch_verbatim_cap': 3,
               'counts': dict(counts), 'verified_range_payload_bytes': received, 'written_sentences': TARGET,
               'draw': 'Python 3.11 Random.sample from sorted eligible (global row, start, end) occurrences; sample order',
               'written_pages': len({k[0] for k in selected}),
               'written_grouped_sites': len({details[k][1] for k in selected} - {None}),
               'written_distinct_surfaces': len(selected_counts), 'written_bytes': len(binary),
               'ordered_occurrences_sha256': hashlib.sha256(b''.join(assembly.PACK.pack(details[k][0], *k)
                                                                    for k in selected)).hexdigest(),
               'text_file_sha256': hashlib.sha256(binary).hexdigest(),
               'text_format': 'UTF-8 with LF; decimal ordinal, tab, exact original sentence, LF'}
    manifest._publish(args.receipt, manifest.canonical(receipt) + b'\n')
    print(json.dumps({k: receipt[k] for k in ('written_sentences', 'written_pages', 'written_grouped_sites',
                                               'text_file_sha256')}), flush=True)
    if args.lexical:
        from sample_lexical_presence import merge
        evidence = merge(raw_summaries, ((k[0], details[k][2]) for k in selected), path=args.lexical)
        manifest._publish(args.lexical_output, manifest.canonical(evidence) + b'\n')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--state', type=Path, default=STATE)
    p.add_argument('--output', type=Path, default=ROOT / 'local-sample' / 'retained-100000.txt')
    p.add_argument('--receipt', type=Path, default=ROOT / 'docs' / 'retained-100000-frame.json')
    p.add_argument('--workers', type=int, choices=range(1, 7), default=4)
    p.add_argument('--plan-only', action='store_true', help='Only read the local selection metadata')
    p.add_argument('--lexical', type=Path, help='Optional local lookup for the accompanying literal-form measurement')
    p.add_argument('--lexical-output', type=Path, help='Destination for optional aggregate literal evidence')
    args = p.parse_args()
    if bool(args.lexical) != bool(args.lexical_output):
        p.error('--lexical and --lexical-output are required together')
    collect(args)


if __name__ == '__main__':
    os.umask(0o077)
    main()
