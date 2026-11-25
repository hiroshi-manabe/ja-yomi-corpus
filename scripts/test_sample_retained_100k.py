import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import sample_retained_100k as sample
from selection_manifest import Entry


class QualitySampleTest(unittest.TestCase):
    def test_all_raw_pages_reach_current_selector_and_replay_binds_source(self):
        documents = [
            {'text': 'その日は母の入院について話した。', 'url': 'https://example.org/one'},
            {'text': '記事では判決を紹介していた。', 'url': 'https://example.org/two'},
        ]
        class Selector:
            def candidates(self, record, row, *, counts):
                counts['fragments'] += 1
                return [Entry.from_text(row, 0, len(record['text']), record['text'])]

        header = {'first_row': 7, 'rows': 2, 'ipc_sha256': 'b' * 64}
        policy = 'a' * 64
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            (directory/'quality'/policy).mkdir(parents=True)
            db = directory/'quality'/policy/'000-0000.json'
            with (patch.object(sample, 'group_header', return_value=header),
                  patch.object(sample, 'SELECTOR', Selector()),
                  patch.object(sample, 'read_group', return_value=iter(enumerate(documents, 7))) as read):
                result = sample.assess_group((directory, 0, 0, policy))
                self.assertEqual(result[3], {'fragments': 2})
                self.assertEqual([e.recover(data['text']) for e, data in zip(result[2], documents, strict=True)],
                                 [data['text'] for data in documents])
                self.assertEqual(sample.assess_group((directory, 0, 0, policy)), result)
                read.assert_called_once()
                raw = db.read_bytes()
                for data in documents:
                    self.assertNotIn(data['text'].encode(), raw)
                obj = json.loads(raw)
                obj['result']['n'] += 1
                db.write_text(json.dumps(obj))
                with self.assertRaisesRegex(ValueError, 'algorithm or payload'):
                    sample.assess_group((directory, 0, 0, policy))

    def test_context_cap_precedes_reproducible_uniform_occurrence_draw(self):
        text = 'この話を知っています。'
        alternatives = [text] * 6 + ['あれは本当だろう。', 'この本は学校で読んだ。']
        entries = [Entry.from_text(i, 0, len(t), t) for i, t in enumerate(alternatives)]
        batches = {(0, 0): entries[:4], (0, 1): entries[4:]}
        def read_group(_directory, _number, group):
            return [(e.row, {'text': alternatives[e.row]}) for e in batches[0, group]]

        with (patch.object(sample, 'TARGET', 5), patch.object(sample, 'read_group', side_effect=read_group),
              patch('quality_policy.MINIMUM_SENTENCES_PER_DOCUMENT', 1)):
            got, before, after, per_stage = sample.cap_and_sample('.', batches)
            self.assertEqual((before, after), (8, 5))
            self.assertEqual(per_stage['identical_surface_cap'], 3)
            self.assertEqual(sum(e.digest == entries[0].digest for e in got), 3)
            self.assertEqual(got, sample.cap_and_sample('.', dict(reversed(list(batches.items()))))[0])

    def test_fixed_source_geometry_uses_no_private_selection(self):
        pairs = sample.read_frame()
        self.assertEqual(len(pairs), 105)
        self.assertEqual(sum(len(gs) for _, gs in pairs), 240)
        self.assertEqual(hashlib.sha256(sample.FRAME.read_bytes()).hexdigest(), sample.FRAME_BYTES_SHA)


if __name__ == '__main__':
    unittest.main()
