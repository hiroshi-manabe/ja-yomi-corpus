from collections import Counter
from types import SimpleNamespace
import unittest

import pyarrow as pa
import pyarrow.parquet as pq

import rare_crawl_year_coverage as study


class RareCrawlYearsTest(unittest.TestCase):
    def test_distinguishes_unassessed_stages_from_observed_zero(self):
        rows = [(1, 5, {'guarded': Counter(contributing_pages=2, sentences=3), 'polished': Counter()}),
                (1, 5, {'guarded': Counter(contributing_pages=1, sentences=3), 'polished': Counter()})]
        result = study.summarize(rows, ('guarded', 'polished', 'precision'))
        self.assertEqual((result['original_groups'], result['original_shards'], result['original_pages']), (2, 1, 10))
        self.assertEqual(result['stages']['guarded']['contributing_groups'], 2)
        self.assertEqual(result['stages']['guarded']['contributing_shards'], 1)
        self.assertEqual(result['stages']['guarded']['sentences'], 6)
        self.assertEqual(result['stages']['polished']['sentences'], 0)
        self.assertIsNone(result['stages']['precision']['sentences'])

    def test_checks_every_full_date_and_uses_only_the_date_projection(self):
        dates = ['2014-01-03T00:00:00Z', '2014-04-12T12:34:56Z', '2014-06-13T00:00:00Z']
        table = pa.table({'date': dates, 'unrelated': [1, 2, 3]})
        buf = pa.BufferOutputStream()
        pq.write_table(table, buf, row_group_size=3)
        group = study.source.Group(0, 1000, 3)

        def records(i, columns):
            self.assertEqual((i, columns), (0, ('date',)))
            return enumerate(({'date': d} for d in dates), start=1000)

        with pq.ParquetFile(pa.BufferReader(buf.getvalue())) as parquet:
            reader = SimpleNamespace(parquet=parquet, rows=records)
            _, kept = study.verify_dates(reader, group, '2014', {'test': Counter({1000: 1, 1001: 2})})
            self.assertEqual(kept['test'], {'contributing_pages': 2, 'sentences': 3})
            with self.assertRaisesRegex(ValueError, 'footer extrema'):
                study.verify_dates(reader, group, '2015', {})
            dates[1] = '2014-04-99T12:34:56Z'
            with self.assertRaisesRegex(ValueError, 'Decoded capture dates'):
                study.verify_dates(reader, group, '2014', {})


if __name__ == '__main__':
    unittest.main()
