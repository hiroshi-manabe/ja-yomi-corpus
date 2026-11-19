"""Verify the five regular groups certified as 2014 or 2015 in the all-shard footer study."""

import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path

import crawl_period_coverage as study
import selection_manifest as manifest
import source_snapshot as source


# Shard and Parquet group, each covering 1,000 pages. No individual page is identified.
GROUPS = ((3, 5, '2014'), (10, 4, '2014'), (10, 857, '2014'), (24, 7, '2015'), (30, 803, '2014'))
YEARS = ('2014', '2015')
REFERENCE = '216c6600b63594e6fe96a5632ef0838663915f7629c07931a530d37992af6589'


def verify_dates(reader, group, expected, counts):
    index = reader.parquet.schema_arrow.get_field_index('date')
    if (index < 0 or str(reader.parquet.schema_arrow.field(index).type) != 'string'
            or reader.parquet.metadata.schema.column(index).path != 'date'):
        raise ValueError("Source date field differs from the matched study")
    bounds = reader.parquet.metadata.row_group(group.number).column(index).statistics
    if study.fixed_bounds(bounds, study.year) != expected:
        raise ValueError("Original footer extrema do not certify the expected year")
    digest = hashlib.sha256()
    pages = 0
    selected = defaultdict(Counter)
    for row, record in reader.rows(group.number, columns=('date',)):
        if (set(record) != {'date'} or row != group.first_row + pages
                or study.year(record['date']) != expected):
            raise ValueError("Decoded capture dates disagree with the source order or verified bounds")
        pages += 1
        digest.update(manifest.canonical(record['date']) + b'\n')
        for name, remaining in counts.items():
            n = remaining.pop(row, 0)
            selected[name]['contributing_pages'] += bool(n)
            selected[name]['sentences'] += n
    if pages != group.rows or any(counts.values()):
        raise ValueError("A source date or selected row is missing")
    return digest.hexdigest(), selected


def summarize(rows, names):
    result = {}
    for name in names:
        seen = [(n, size, observations[name]) for n, size, observations in rows if name in observations]
        positive = [(n, counts) for n, _, counts in seen if counts['sentences']]
        result[name] = {
            'assessed_groups': len(seen),
            'assessed_source_pages': sum(size for _, size, _ in seen),
            'contributing_groups': len(positive) if seen else None,
            'contributing_shards': len({n for n, _ in positive}) if seen else None,
            'contributing_pages': sum(c['contributing_pages'] for _, c in positive) if seen else None,
            'sentences': sum(c['sentences'] for _, c in positive) if seen else None,
        }
    return {'original_groups': len(rows), 'original_shards': len({n for n, _, _ in rows}),
            'original_pages': sum(size for _, size, _ in rows), 'stages': result}


def assess(guarded, polished, precision, assembled=None):
    reference = study.json_read(study.ROOT / 'docs/crawl-period-matched-first45.json')
    if study.sites.digest(reference) != REFERENCE:
        raise ValueError("Historical search geometry or certified counts changed")
    stages = study.active_inputs(guarded, polished, precision, assembled)
    regular = {'frame_recipe': reference['frame_recipe']}
    prefix = reference['precision_prefix_shards']
    for name in study.NAMES[:3]:
        if (stages[name][2] != reference['policies'][name]
                or stages[name][1]['frame_recipe'] != regular['frame_recipe']):
            raise ValueError("Selection lineage differs from the historical study")
    if len({(n, g) for n, g, _ in GROUPS}) != len(GROUPS):
        raise ValueError("Repeated source group")
    catalog = source.shards()
    final = manifest._inventory(assembled, stages['assembled'][2], False) if assembled else None
    bindings = []
    observations = defaultdict(list)
    for n, group_id, year in GROUPS:
        shard = catalog[n]
        if (group_id not in manifest.expected_frame(regular, shard)
                or group_id == study.matched.group_number(shard, regular)):
            raise ValueError("The year check must use a regular group outside the original matched search")
        active = stages if n < prefix or assembled else {k: stages[k] for k in study.NAMES[:2]}
        group, counts, blocks, summaries = study.membership(shard, group_id, active)
        if final and summaries['assembled'] != final['shards'][n]['logical_sha256']:
            raise ValueError("Final group belongs to a different assembled inventory")
        with source.open_shard(shard, read_ahead=0) as reader:
            if group != reader.groups[group_id]:
                raise ValueError("Selected group differs from original date projection")
            digest, selected = verify_dates(reader, group, year, counts)
        observations[year].append((n, group.rows, selected))
        bindings.append([n, group_id, group.first_row, group.rows, year, digest, blocks, summaries])
    if set(observations) != set(YEARS):
        raise ValueError("Expected both years")
    totals = {y: summarize(observations[y], stages) for y in YEARS}
    for y, counts in totals.items():
        expected = reference['footer_feasibility']['regular_production']['known_year_' + y]
        if [counts['original_groups'], counts['original_pages']] != expected:
            raise ValueError("Replayed groups do not exhaust the historical certificate count")
        if any(reference['panels']['all_shards']['capture_year'].get(y, [])):
            raise ValueError("Expected this year to be absent in the independently chosen matched groups")
    return {
        'source_revision': source.REVISION,
        'parent_crawl_study_sha256': REFERENCE,
        'scope': 'All regular production groups whose footer endpoints and null count certified 2014 or 2015. '
                 'Mixed-year groups may contain additional pages.',
        'projected_columns': ['date'],
        'policies': {k: s[2] for k, s in stages.items()},
        'precision_scope': 'all five groups' if assembled else f'groups within first {prefix} shards only',
        'original_geometry_ordered_dates_memberships_and_committed_shards_sha256': study.sites.digest(bindings),
        'years': totals,
        **({'assembled_inventory_sha256': study.sites.digest(final)} if final else {}),
    }


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    for stage in study.NAMES[:3]:
        cli.add_argument(stage, type=Path)
    cli.add_argument('--assembled', type=Path, help='Final assembled directory. Includes Q5 on all five groups.')
    cli.add_argument('--output', type=Path, required=True)
    args = cli.parse_args()
    data = assess(args.guarded, args.polished, args.precision, args.assembled)
    manifest._publish(args.output, (json.dumps(data, indent=2, ensure_ascii=False) + '\n').encode())
