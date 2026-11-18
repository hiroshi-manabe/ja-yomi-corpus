import base64
import copy
import csv
import hashlib
import io
import json
import unittest
import zipfile
from unittest.mock import patch

import external_selection as external
import hoshizora_selection as slib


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


class CombinedSelectionTest(unittest.TestCase):
    def setUp(self):
        self.package = json.loads(external.DEFAULT.with_name('external-selection-v2.json').read_bytes())

    def test_combined_retains_original_manifest_and_rejects_unreviewed_changes(self):
        self.assertEqual(self.package['aozora'], json.loads(external.DEFAULT.read_bytes()))
        self.assertEqual(external.verify(self.package), {'sources': 2, 'sentences': 2})
        with patch.object(external, '_replay', return_value=[{'origin': 'aozora'}]), \
                patch.object(slib, 'resolve', return_value={'origin': 'hoshizora-bunko'}):
            self.assertEqual([r['origin'] for r in external.resolve(self.package)], ['aozora', 'hoshizora-bunko'])
        self.package['hoshizora']['span']['chapter'] = 2
        with self.assertRaisesRegex(ValueError, 'Unreviewed'):
            external.verify(self.package)
        self.package['aozora'] = {}
        with self.assertRaises(ValueError):
            external.verify(self.package)

    def test_add_reviewed_essay_without_changing_previously_saved_sets(self):
        supplement = json.loads(external.DEFAULT.with_name('aozora-sixfold-supplement.json').read_bytes())
        original = copy.deepcopy(self.package)
        merged = external.merge_aozora(self.package, supplement)
        self.assertEqual(self.package, original)
        self.assertEqual(external.verify(supplement), {'sources': 1, 'sentences': 1})
        self.assertEqual(external.verify(merged), {'sources': 3, 'sentences': 3})
        self.assertEqual(external.merge_aozora(merged, supplement), merged)
        self.assertEqual(external.merge_aozora(self.package['aozora'], supplement), merged['aozora'])
        invalid = copy.deepcopy(supplement)
        invalid['works'][0]['spans'][0]['end'] -= 1
        with self.assertRaisesRegex(ValueError, 'unreviewed'):
            external.merge_aozora(merged, invalid)

    def test_original_record_applies_cc0_to_work_and_uses_complete_original_chapter_line(self):
        surface = 'これは原本にある一文です。'
        paragraph = '庭を眺めた。<br>' + surface
        work = copy.deepcopy(self.package['hoshizora'])
        link = 'href="https://creativecommons.org/publicdomain/zero/1.0/deed.ja" rel="license"'
        page = ('<h1>初恋ごっこ</h1><a href="/a/21058/" rel="author"><img alt="熊三蔵"></a>'
                '<li>恋愛</li><li>成人向け</li><p>小学5年から51歳。和美も同じ51歳。</p>'
                '<section id="chapter1" data-text><p>' + paragraph + '</p></section>'
                '<div class="outline-license"><strong>Public Domain</strong>自由に複製、改変・翻案、配布'
                f'<a {link}></a></div>')

        def pin(content):
            raw = content.encode()
            work.update(original_bytes=len(raw), html_sha256=slib._sha(raw),
                        cdx_sha1_base32=base64.b32encode(hashlib.sha1(raw).digest()).decode())
            begin = content.index(surface)
            offset = len(content[:begin].encode())
            work['span'].update(start=begin, end=begin + len(surface), byte_start=offset,
                                byte_end=offset + len(surface.encode()),
                                digest=hashlib.blake2b(surface.encode(), digest_size=16).hexdigest(),
                                paragraph_sha256=slib._sha(paragraph.encode()))
            return raw

        self.assertEqual(slib._check_html(pin(page), work), surface)
        work['span']['byte_start'] -= 1
        with self.assertRaises(ValueError):
            slib._check_html(page.encode(), work)
        wrong_scope = page.replace(link, '') + f'<footer><a {link}></a></footer>'
        with self.assertRaisesRegex(ValueError, 'work-specific'):
            slib._check_html(pin(wrong_scope), work)
        with self.assertRaisesRegex(ValueError, 'character evidence'):
            slib._check_html(pin(page.replace('和美も同じ51歳', '年齢不明')), work)
        with self.assertRaisesRegex(ValueError, 'outside the reviewed chapter'):
            slib._check_html(pin(page.replace('id="chapter1"', 'id="chapter2"')), work)


if __name__ == '__main__':
    unittest.main()
