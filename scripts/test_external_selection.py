import copy
import csv
import hashlib
import io
import json
import unittest
import zipfile
from unittest.mock import patch

import external_selection as external


def packed(name, data):
    output = io.BytesIO()
    with zipfile.ZipFile(output, 'w') as archive:
        archive.writestr(name, data)
    return output.getvalue()


class ExternalSelectionTest(unittest.TestCase):
    def setUp(self):
        self.approved = json.loads(external.DEFAULT.read_bytes())
        self.source = '作品名\r\n\r\n　庭の花が咲いた。彼は外へ出た。\r\n\r\n底本：例\r\n'
        self.surface = '彼は外へ出た。'
        self.raw = self.source.encode('shift_jis')
        start = self.source.index(self.surface)
        end = start + len(self.surface)
        self.span = {
            'start': start, 'end': end,
            'byte_start': len(self.source[:start].encode('shift_jis')),
            'byte_end': len(self.source[:end].encode('shift_jis')),
            'digest': hashlib.blake2b(self.surface.encode(), digest_size=16).hexdigest(),
            'paragraph_sha256': external._sha(self.source.splitlines()[2].encode())}

    def test_registered_review_discards_forged_spans_and_duplicates(self):
        self.assertEqual(external.verify(self.approved), {'sources': 1, 'sentences': 1})
        altered = copy.deepcopy(self.approved)
        altered['works'][0]['spans'][0]['start'] += 1
        with self.assertRaisesRegex(ValueError, 'unreviewed'):
            external.verify(altered)
        with self.assertRaisesRegex(ValueError, 'Duplicate'):
            external.verify({**self.approved, 'works': self.approved['works'] * 2})

    def test_exact_original_bytes_and_context(self):
        self.assertEqual(external._check_span(self.raw, self.source, self.span), self.surface)
        for key, value in [('end', len(self.source)), ('byte_start', 0), ('byte_end', self.span['byte_end']-2),
                           ('paragraph_sha256', '0'*64), ('digest', '1'*32)]:
            with self.subTest(field=key), self.assertRaises(ValueError):
                external._check_span(self.raw, self.source, {**self.span, key: value})

    def test_complete_replay_checks_catalogue_rights_and_all_paragraph_bytes(self):
        work = copy.deepcopy(self.approved['works'][0])
        source_zip = packed(work['member'], self.raw)
        work.update(zip_sha256=external._sha(source_zip), member_sha256=external._sha(self.raw), spans=[self.span])
        row = {**work['bibliography'], '作品ID': work['work_id'], '人物ID': work['author_id'],
               'テキストファイルURL': f"https://www.aozora.gr.jp/cards/{work['author_id']}/files/{work['zip_name']}"}

        def replay(row, body):
            csv_file = io.StringIO(newline='')
            writer = csv.DictWriter(csv_file, fieldnames=list(row))
            writer.writeheader()
            writer.writerow(row)
            catalog_zip = packed('list_person_all_extended_utf8.csv', csv_file.getvalue().encode('utf-8-sig'))
            def fetch(path):
                return catalog_zip if path == external.CATALOG else body
            with patch.object(external, 'CATALOG_HASH', external._sha(catalog_zip)):
                return external._replay({'works': [work]}, fetch)

        self.assertEqual(replay(row, source_zip)[0]['surface'], self.surface)
        with self.assertRaisesRegex(ValueError, 'Archive digest'):
            replay(row, packed(work['member'], self.raw + b' '))
        with self.assertRaisesRegex(ValueError, 'rights'):
            replay({**row, '作品著作権フラグ': 'あり'}, source_zip)
        with self.assertRaisesRegex(ValueError, 'missing'):
            replay({**row, '作品ID': '000001'}, source_zip)


if __name__ == '__main__':
    unittest.main()
