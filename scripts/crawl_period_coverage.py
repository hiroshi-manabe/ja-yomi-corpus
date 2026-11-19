"""Compare Common Crawl capture periods across the existing one-group-per-shard FineWeb2 frame."""

import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re

import audit_final_selection as audit
import compare_precision_coverage as matched
import selection_manifest as manifest
import site_concentration as sites
import source_snapshot as source


ROOT = Path(__file__).resolve().parents[1]
COLUMNS = ('date', 'dump')
UNKNOWN = 'unknown'
DATE = re.compile(r'[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]+)?Z')
DUMP = re.compile(r'CC-MAIN-([0-9]{4})-([0-9]{2})')
NAMES = ('guarded', 'polished', 'precision', 'assembled')
EARLY_STUDY_SHARDS = 45
DIMENSIONS = ('capture_year', 'crawl_dump', 'field_agreement')


def json_read(path):
    return json.loads(Path(path).read_bytes())


def year(value):
    """The pinned string encoding uses an explicit UTC suffix."""
    if not isinstance(value, str) or not DATE.fullmatch(value):
        return UNKNOWN
    try:
        return f'{datetime.fromisoformat(value).astimezone(timezone.utc).year:04d}'
    except ValueError:
        return UNKNOWN


def campaign(value):
    match = DUMP.fullmatch(value) if isinstance(value, str) else None
    return value if match and 1 <= int(match[2]) <= 53 else UNKNOWN


def categories(date, dump):
    y = year(date)
    event = campaign(dump)
    if y == UNKNOWN or event == UNKNOWN:
        statuses = []
        for field, value, parsed in [('date', date, y), ('dump', dump, event)]:
            if parsed == UNKNOWN:
                statuses.append(field + ('_missing' if value in (None, '') else '_unrecognized'))
        status = '+'.join(statuses)
    else:
        status = 'same_year' if y == event[8:12] else 'different_year'
    return y, event, status


def fixed_bounds(statistics, classify):
    if (statistics is None or not statistics.has_min_max or not statistics.has_null_count
            or statistics.null_count != 0):
        return None
    low, high = classify(statistics.min), classify(statistics.max)
    return low if low != UNKNOWN and low == high else None


def footer_counts(reader, regular):
    schema = reader.parquet.schema_arrow
    if any(name not in schema.names or str(schema.field(name).type) != 'string' for name in COLUMNS):
        raise ValueError("Pinned capture columns missing or type changed")
    meta = reader.parquet.metadata
    # Flat Parquet leaf indices are used below, so check the physical column names once.
    columns = [schema.get_field_index(name) for name in COLUMNS]
    if any(meta.schema.column(i).path != name for i, name in zip(columns, COLUMNS, strict=True)):
        raise ValueError("Capture metadata is no longer stored in the expected flat columns")
    result = {key: Counter() for key in ('all_source', 'regular_production')}
    for geometry in reader.groups:
        group = meta.row_group(geometry.number)
        y = fixed_bounds(group.column(columns[0]).statistics, year)
        dump = fixed_bounds(group.column(columns[1]).statistics, campaign)
        labels = ['total', 'known_year' if y else 'decode_year', 'known_dump' if dump else 'decode_dump']
        labels.append('known_year_and_dump' if y and dump else 'decode_either')
        if y:
            labels.append('known_year_' + y)
        for frame in ('all_source', 'regular_production') if geometry.number in regular else ('all_source',):
            for label in labels:
                result[frame][label, 'groups'] += 1
                result[frame][label, 'pages'] += geometry.rows
    return result


def active_inputs(guarded, polished, precision, assembled):
    stages = {}
    for name, directory in zip(NAMES, (guarded, polished, precision, assembled), strict=True):
        if directory is None:
            continue
        settings, policy = audit.policy(directory)
        if (settings.get('source') != source.REVISION or not settings.get('frame_recipe')
                or (stages and (settings['frame_recipe'] != stages['guarded'][1]['frame_recipe']
                                or settings.get('base_policy') != list(stages.values())[-1][2]))):
            raise ValueError("Compared stages must share the production frame and direct policy ancestry")
        stages[name] = (directory, settings, policy)
    return stages


def membership(shard, number, stages):
    geometry = previous = parent_summary = None
    row_counts, bindings, summaries = {}, {}, {}
    for name, (directory, settings, policy) in stages.items():
        with manifest.ShardManifest(directory, shard, policy, readonly=True) as db:
            group, entries = audit.block(db, number)
            summary = db.summary(frame=manifest.expected_frame(settings, shard))
        if geometry is not None and geometry != group:
            raise ValueError("Mismatched source geometry")
        if name in ('polished', 'precision'):
            receipt = json_read(directory / 'provenance' / f'{shard.number:03d}.json')
            if (receipt != {'base': parent_summary, 'refined': summary}
                    or not set(entries).issubset(previous)):
                raise ValueError("Refinement decisions do not agree with committed lineage")
        geometry = group
        previous = set(entries)
        parent_summary = summary
        summaries[name] = summary['logical_sha256']
        row_counts[name] = Counter(e.row for e in entries)
        payload, count = manifest._encode(group, entries)
        bindings[name] = [name, count, hashlib.sha256(payload).hexdigest()]
    return geometry, row_counts, bindings, summaries


def measured_rows(records, geometry, decisions):
    """Each selected page contributes once per stage, each selected occurrence once."""
    counts = defaultdict(Counter)
    digest = hashlib.sha256()
    seen = 0
    for row, record in records:
        if row != geometry.first_row + seen or set(record) != set(COLUMNS):
            raise ValueError("Missing, reordered, or unexpected projected page metadata")
        seen += 1
        values = [record[field] for field in COLUMNS]
        digest.update(manifest.canonical(values) + b'\n')
        keys = categories(*values)
        weights = {'source_pages': 1}
        for name, page_counts in decisions.items():
            n = page_counts.pop(row, 0)
            if n:
                weights[name + '_pages'] = 1
                weights[name + '_sentences'] = n
        for dimension, key in zip(DIMENSIONS, keys, strict=True):
            counts[dimension, key].update(weights)
    if seen != geometry.rows or any(decisions.values()):
        raise ValueError("Projected pages do not cover the source and every selected row")
    return counts, digest.hexdigest()


def measure(shard, stages):
    settings = {'frame_recipe': stages['guarded'][1]['frame_recipe']}
    regular = manifest.expected_frame(settings, shard)
    number = matched.group_number(shard, settings)
    group, row_counts, bindings, summaries = membership(shard, number, stages)
    with source.open_shard(shard, read_ahead=0) as reader:
        if group != reader.groups[number]:
            raise ValueError("Selected block disagrees with pinned Parquet geometry")
        footer = footer_counts(reader, regular)
        counts, column_digest = measured_rows(reader.rows(number, columns=COLUMNS), group, row_counts)
        raw_group = reader.parquet.metadata.row_group(number)
        for index, (dimension, classify) in enumerate(zip(DIMENSIONS[:2], (year, campaign), strict=True)):
            col = reader.parquet.schema_arrow.get_field_index(COLUMNS[index])
            bound = fixed_bounds(raw_group.column(col).statistics, classify)
            if bound and counts[dimension, bound]['source_pages'] != group.rows:
                raise ValueError("Footer-certified group disagrees with full decoded column values")
    return group, counts, bindings, summaries, column_digest, footer


def panel(groups, names):
    metrics = ['source_pages'] + [n + suffix for n in names for suffix in ('_pages', '_sentences')]
    heads = [*metrics, 'source_groups', *(n + '_groups' for n in names)]
    values = defaultdict(Counter)
    for _, counts, *_ in groups:
        for bucket, observed in counts.items():
            for metric in metrics:
                values[bucket][metric] += observed[metric]
            values[bucket]['source_groups'] += bool(observed['source_pages'])
            for name in names:
                values[bucket][name + '_groups'] += bool(observed[name + '_pages'])
    data = {}
    for dimension in DIMENSIONS:
        keys = sorted(label for d, label in values if d == dimension)
        if dimension in ('capture_year', 'crawl_dump') and UNKNOWN not in keys:
            keys.append(UNKNOWN)
        data[dimension] = {key: [values[dimension, key][h] for h in heads] for key in keys}
    totals = {h: sum(row[i] for row in data['capture_year'].values()) for i, h in enumerate(metrics)}
    if any(sum(row[i] for row in data[d].values()) != totals[h] for i, h in enumerate(metrics)
           for d in DIMENSIONS):
        raise ValueError("Dimension totals differ")
    return {'shards_and_groups': len(groups), 'totals': totals, 'columns': heads, **data}


def check_old(results, filename, names):
    old = json_read(ROOT / 'docs' / filename)
    numbers = old['shards']
    bindings = [[i, results[i][0].number, results[i][0].rows, [results[i][2][n] for n in names]]
                for i in numbers]
    digest = sites.digest(bindings)
    totals = panel([results[i] for i in numbers], names)['totals']
    if (old['source_revision'] != source.REVISION or old['group_seed'] != matched.SEED
            or digest != old['ordered_groups_and_decisions_sha256']
            or totals['source_pages'] != old['source_documents']['total']
            or any(totals[n + suffix] != old['stages'][n][kind]['total'] for n in names
                   for suffix, kind in [('_pages', 'documents'), ('_sentences', 'sentences')])):
        raise ValueError("Historical site report does not have the same pages and decisions")
    return {'report_sha256': sites.digest(old), 'ordered_groups_and_decisions_sha256': digest, 'totals': totals}


def assembled_binding(stages, groups):
    final_binding = {}
    if 'assembled' in stages:
        directory, _, policy = stages['assembled']
        inventory = manifest._inventory(directory, policy, False)
        if [g[3]['assembled'] for g in groups] != [s['logical_sha256'] for s in inventory['shards']]:
            raise ValueError("Assembled inventory changed during the crawl-period comparison")
        final_binding['assembled_inventory_sha256'] = sites.digest(inventory)
        final_binding['assembled_web_sentences'] = inventory['sentences']
    return final_binding


def assess(stages, prefix, workers):
    catalog = source.shards()
    if not 12 <= prefix <= len(catalog) or not 1 <= workers <= 4:
        raise ValueError("Use at least the historical twelve-shard prefix and 1–4 readers")
    if 'assembled' in stages and prefix != len(catalog):
        raise ValueError("Final comparison requires all precision and assembled shards")
    def task(shard):
        active = stages if shard.number < prefix else {n: stages[n] for n in ('guarded', 'polished')}
        return measure(shard, active)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        groups = list(pool.map(task, catalog))
    prefix_names = list(stages)
    full_names = prefix_names if prefix == len(catalog) else ['guarded', 'polished']
    panels = {'all_shards': panel(groups, full_names)}
    if prefix < len(catalog):
        panels['precision_prefix'] = panel(groups[:prefix], prefix_names)
        panels['remaining_shards'] = panel(groups[prefix:], full_names)
    elif len(catalog) > EARLY_STUDY_SHARDS:
        panels['first_45_shards'] = panel(groups[:EARLY_STUDY_SHARDS], full_names)
        panels['remaining_shards'] = panel(groups[EARLY_STUDY_SHARDS:], full_names)
    bindings = [[i, g.number, g.first_row, g.rows, b, summaries, cols]
                for i, (g, _, b, summaries, cols, _) in enumerate(groups)]
    footer = {}
    for name in groups[0][-1]:
        counts = Counter()
        for group in groups:
            counts.update(group[-1][name])
        footer[name] = {k: [counts[k, 'groups'], counts[k, 'pages']] for k, _ in sorted(counts)}
    if footer['all_source']['total'] != [sum(s.groups for s in catalog), source.POPULATION]:
        raise ValueError("All-source footer pass is incomplete")
    site_proofs = {filename: check_old(groups, filename, names) for filename, names in (
        ('site-concentration-first12.json', NAMES[:3]),
        ('site-concentration-guarded-all-shards.json', NAMES[:1]),
    )}
    return {
        **assembled_binding(stages, groups), 'source_revision': source.REVISION, 'frame_recipe': stages['guarded'][1]['frame_recipe'],
        'group_seed': matched.SEED, 'precision_prefix_shards': prefix,
        'policies': {name: stage[2] for name, stage in stages.items()},
        'ordered_geometry_memberships_committed_shards_and_capture_columns_sha256': sites.digest(bindings),
        'projected_columns': list(COLUMNS), 'prior_site_report_checks': site_proofs, 'panels': panels,
        'footer_columns': ['groups', 'pages'], 'footer_feasibility': footer,
        'semantics': 'UTC capture year from date, separate Common Crawl campaign from dump. '
                     'Source pages, contributing pages, and selected occurrence counts are separate. '
                     'Each matched group belongs to a distinct shard. Footer year counts use both full UTC '
                     'extrema and zero known nulls under the ISO timestamp encoding. These are crawl dates.',
    }


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in NAMES[:3]:
        parser.add_argument(name, type=Path)
    parser.add_argument('--assembled', type=Path, help='Complete final web selection')
    parser.add_argument('--precision-shards', type=int, default=175,
                        help='Size of the predetermined completed precision prefix')
    parser.add_argument('--workers', type=int, default=2)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    stages = active_inputs(args.guarded, args.polished, args.precision, args.assembled)
    report = assess(stages, args.precision_shards, args.workers)
    manifest._publish(args.output, (json.dumps(report, ensure_ascii=False, indent=2) + '\n').encode())
