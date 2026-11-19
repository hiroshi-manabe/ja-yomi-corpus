from collections import Counter
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import crawl_period_coverage as study


class CrawlCoverageTest(unittest.TestCase):
    def test_exact_campaign_and_unknown_dates_are_separate(self):
        self.assertEqual(study.categories('2018-12-31T23:59:59.25Z', 'CC-MAIN-2019-04'),
                         ('2018', 'CC-MAIN-2019-04', 'different_year'))
        self.assertEqual(study.categories('2019-02-30T00:00:00Z', None),
                         ('unknown', 'unknown', 'date_unrecognized+dump_missing'))
        self.assertEqual(study.categories(None, 'unexpected-data'),
                         ('unknown', 'unknown', 'date_missing+dump_unrecognized'))
        self.assertEqual(study.categories('2019-01-01T00:00:00Z', 'CC-MAIN-2019-04')[-1],
                         'same_year')

    def test_counts_pages_occurrences_and_supported_groups_with_unknowns(self):
        group = study.source.Group(0, 10, 3)
        records = [
            (10, {'date': '2019-12-31T23:00:00Z', 'dump': 'CC-MAIN-2020-04'}),
            (11, {'date': '2020-01-01T00:00:00Z', 'dump': 'CC-MAIN-2020-04'}),
            (12, {'date': '', 'dump': None}),
        ]
        counts, original = study.measured_rows(iter(records), group, {'precision': Counter({10: 2, 12: 1})})
        result = study.panel([(group, counts)], ['precision'])
        self.assertEqual(result['totals'], {'source_pages': 3, 'precision_pages': 2, 'precision_sentences': 3})
        self.assertEqual(result['capture_year']['unknown'], [1, 1, 1, 1, 1])
        self.assertEqual(result['crawl_dump']['CC-MAIN-2020-04'], [2, 1, 2, 1, 1])
        self.assertEqual(result['capture_year']['2020'], [1, 0, 0, 1, 0])
        records[0][1]['date'] = '2019-12-31T23:00:01Z'
        same, changed = study.measured_rows(iter(records), group, {'precision': Counter({10: 2, 12: 1})})
        self.assertEqual(same, counts)
        self.assertNotEqual(changed, original)
        with self.assertRaisesRegex(ValueError, 'Missing, reordered'):
            study.measured_rows(iter(reversed(records)), group, {})

    def test_footer_requires_two_valid_extrema_no_nulls_and_checks_regular_frame(self):
        import pyarrow as pa
        import pyarrow.parquet as pq

        output = pa.BufferOutputStream()
        table = pa.table({'date': ['2019-12-01T00:00:00Z', '2019-12-31T23:59:59Z',
                                   '2019-12-31T23:59:59Z', '2020-01-01T00:00:00Z',
                                   '2020-01-01T00:00:00Z', None],
                          'dump': ['CC-MAIN-2019-49', 'CC-MAIN-2019-49', 'CC-MAIN-2019-49',
                                   'CC-MAIN-2020-05', 'CC-MAIN-2020-05', 'CC-MAIN-2020-05']})
        pq.write_table(table, output, row_group_size=2)
        groups = [study.source.Group(i, i * 2, 2) for i in range(3)]
        with pq.ParquetFile(pa.BufferReader(output.getvalue())) as parquet:
            result = study.footer_counts(SimpleNamespace(parquet=parquet, groups=groups), {0, 2})
        self.assertEqual(result['all_source']['total', 'pages'], 6)
        self.assertEqual(result['all_source']['decode_year', 'groups'], 2)
        self.assertEqual(result['all_source']['known_dump', 'groups'], 2)
        self.assertEqual(result['regular_production']['decode_year', 'groups'], 1)
        self.assertEqual(result['regular_production']['known_year_and_dump', 'pages'], 2)
        self.assertIsNone(study.fixed_bounds(None, study.year))

    def test_final_joins_every_shard_to_the_complete_assembled_inventory(self):
        groups = [(None, None, None, {'assembled': digest}) for digest in ['a' * 64, 'b' * 64]]
        stages = {'assembled': ('directory', {}, 'policy')}
        inventory = {'shards': [{'logical_sha256': item[3]['assembled']} for item in groups],
                     'sentences': 12}
        self.assertEqual(study.assembled_binding({}, groups), {})
        with patch.object(study.manifest, '_inventory', return_value=inventory) as check:
            self.assertEqual(study.assembled_binding(stages, groups),
                             {'assembled_inventory_sha256': study.sites.digest(inventory),
                              'assembled_web_sentences': 12})
            check.assert_called_once_with('directory', 'policy', False)
            with self.assertRaisesRegex(ValueError, 'Assembled inventory changed'):
                study.assembled_binding(stages, groups[::-1])

    def test_site_binding_checks_the_ordered_decisions_even_when_sizes_match(self):
        group = study.source.Group(9, 100, 1)
        records = [(100, {'date': '2019-12-31T23:59:00Z', 'dump': 'CC-MAIN-2019-52'})]
        counts, _ = study.measured_rows(records, group, {'guarded': Counter({100: 1})})
        binding = {'guarded': ['guarded', 1, 'f' * 64]}
        groups = [(group, counts, binding)]
        site = {'shards': [0], 'source_revision': study.source.REVISION, 'group_seed': study.matched.SEED,
                'source_documents': {'total': 1},
                'stages': {'guarded': {'documents': {'total': 1}, 'sentences': {'total': 1}}},
                'ordered_groups_and_decisions_sha256': study.sites.digest([[0, 9, 1, [binding['guarded']]]])}
        with patch.object(study, 'json_read', return_value=site):
            self.assertEqual(study.check_old(groups, 'toy', ['guarded'])['totals']['guarded_pages'], 1)
            binding['guarded'][2] = '0' * 64
            with self.assertRaisesRegex(ValueError, 'Historical site report'):
                study.check_old(groups, 'toy', ['guarded'])


if __name__ == '__main__':
    unittest.main()
