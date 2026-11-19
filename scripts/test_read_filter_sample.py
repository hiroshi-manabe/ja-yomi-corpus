import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import filter_sample_display as display
import historical_read_filter_sample as reader
import selection_manifest as manifest


class FakeGroupReader:
    def __init__(self, shard):
        self.shard = shard.number
        self.source = self
        self.bytes_received = 10

    def __enter__(self):
        return self

    def __exit__(self, *exception):
        pass

    def rows(self, group, columns):
        if self.shard == 0:
            yield 0, {'text': '気象を学びます。明日は晴れると思います。', 'url': 'https://example.jp/guide'}


class SampleReaderTests(unittest.TestCase):
    def setUp(self):
        text = '気象を学びます。明日は晴れると思います。'
        parts = list(reader.passage_methods.source_fragments(text))
        part = parts[1]
        entry = manifest.Entry.from_text(0, part.start, part.end, text)
        self.stub = {'example_id': 'S01', 'decision': 'retained', 'stage': 'retained',
                     'quality': 'usable', 'sentence_id_sha256': reader.hashlib.sha256(entry.sentence_id.encode()).hexdigest()}
        self.context = {**self.stub, 'previous': parts[0].text, 'text': part.text,
                        'next': '', 'source_host': 'example.jp'}
        self.approval = {'source_revision': reader.source.REVISION, 'source_groups': [[i,0] for i in range(12)],
                         'examples': [self.stub], 'safe_display_count': 1,
                         'examples_with_context_sha256': reader.fingerprint([self.context])}

    def replay(self):
        return reader.recover(self.approval, reader.fingerprint(self.approval))

    @patch.object(display, 'page_is_displayable', return_value=True)
    @patch.object(reader, 'ProjectedShardReader', FakeGroupReader)
    def test_recovers_in_approved_order_and_checks_whole_display(self, _):
        doc, size = self.replay()
        self.assertEqual(doc['examples'], [self.context])
        self.assertEqual(size, 120)
        self.approval['examples_with_context_sha256'] = reader.fingerprint([{**self.context, 'source_host': ''}])
        with self.assertRaisesRegex(reader.SampleReplayError, 'context'):
            self.replay()

    @patch.object(display, 'page_is_displayable', return_value=False)
    @patch.object(reader, 'ProjectedShardReader', FakeGroupReader)
    def test_suppressed_sources_and_missing_occurrences(self, _):
        with self.assertRaisesRegex(reader.SampleReplayError, 'withheld'):
            self.replay()
        self.stub['sentence_id_sha256'] = '0' * 64
        with self.assertRaisesRegex(reader.SampleReplayError, 'missing'):
            self.replay()

    def test_window_checks_the_whole_neighbor_before_cropping(self):
        from types import SimpleNamespace
        parts = [SimpleNamespace(text='https://example.jp ' + '前' * 90),
                 SimpleNamespace(text='説明します。'), SimpleNamespace(text='次' * 85)]
        self.assertEqual(display.brief(parts, 1), ('前' * 70, '説明します。', '次' * 70))
        self.assertFalse(display.window_is_displayable(parts, 1))
        self.assertEqual(display.source_host('https://www.example.jp:8443/path?q=x'), 'www.example.jp')

    def test_rejects_changed_manifest_and_insecure_or_linked_output(self):
        with self.assertRaisesRegex(reader.SampleReplayError, 'differs'):
            reader.recover(self.approval, '0' * 64)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'sample.json'
            manifest._publish(path, b'{}\n')
            reader.check_private_destination(path)
            manifest._publish(path, b'{}\n')
            with self.assertRaises(ValueError):
                manifest._publish(path, b'[]\n')
            self.assertEqual(json.loads(path.read_bytes()), {})
            link = path.with_suffix('.link')
            link.symlink_to(path)
            with self.assertRaises(reader.SampleReplayError):
                reader.check_private_destination(link)
            os.chmod(path, 0o644)
            with self.assertRaises(reader.SampleReplayError):
                reader.check_private_destination(path)


if __name__ == '__main__':
    unittest.main()
