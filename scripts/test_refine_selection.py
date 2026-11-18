import json
import tempfile
import unittest
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import collect_selection as collect
import refine_selection as refine
import selection_manifest as manifest
import source_snapshot as source


class RefinedSelectionTest(unittest.TestCase):
    def test_privacy_change_removes_evidence_from_neighbor(self):
        text = '昨日も釣りに行きました。港に船が着きました。夕食を用意しました。'
        parts = list(refine.passage_methods.source_fragments(text))
        kept = [manifest.Entry.from_text(4, x.start, x.end, text) for x in parts]
        with patch.object(refine.privacy_context, 'withheld_fragment_indices', return_value={1}), \
                patch.object(refine.body_length, 'evaluate_document', return_value=(parts, {'guarded': {2}})) as body:
            self.assertEqual(refine.choose({'text':text, 'url':'https://test.invalid'}, kept), kept[2:])
        body.assert_called_once_with(text, withheld_spans={(parts[1].start, parts[1].end)})
        with self.assertRaisesRegex(ValueError, 'Source text differs'):
            refine.choose({'text':text, 'url':''}, [manifest.Entry(4, 0, 3, b'!' * 16)])

    def test_qualified_and_semantic_omissions_never_keep_an_entry(self):
        text = '子どもと波打ち際で遊びました。港を出る船を見送りました。'
        parts = list(refine.passage_methods.source_fragments(text))
        e = manifest.Entry.from_text(2, parts[0].start, parts[0].end, text)
        rec = {'text':text, 'url':'https://diary.invalid'}
        with patch('source_qualification.qualifies_source', return_value=False), \
                patch.object(refine,'load_matcher',side_effect=AssertionError):
            self.assertEqual(refine.choose(rec, [e], qualify=True, model_directory=Path('test')), [])
        matcher = SimpleNamespace(matches=lambda value: value==text)
        with patch('source_qualification.qualifies_source', return_value=True), \
                patch.object(refine,'load_matcher',return_value=matcher):
            self.assertEqual(refine.choose(rec, [e], qualify=True, model_directory=Path('test')), [])
            self.assertEqual(refine.choose(rec, [e], qualify=True), [e])

    def test_final_source_holds_and_reviewed_surface_in_context(self):
        text = '明日も港に行きます。船に乗りました。空を見上げました。'
        parts = list(refine.passage_methods.source_fragments(text))
        entries = [manifest.Entry.from_text(4, p.start, p.end, text) for p in parts]
        record = {'text': text, 'url': 'https://example.invalid'}
        with patch('personal_source_review.needs_personal_source_review', return_value=True):
            self.assertEqual(refine.final_source_hold(text), 'privacy')
        with patch.object(refine, 'reviewed_spam', return_value=True):
            self.assertEqual(refine.final_source_hold(text), 'quality')
            self.assertEqual(refine.choose(record, entries, final_checks=True), [])
        with patch('surface_polish.reasons', return_value={1:{'attached_report'},2:{'untested'}}), \
                patch.object(refine.body_length, 'evaluate_document', return_value=(parts, {'guarded': {2}})) as body:
            self.assertEqual(refine.choose(record, entries, final_checks=True), entries[2:])
            body.assert_called_once_with(text, withheld_spans={(parts[1].start,parts[1].end)})
        self.assertFalse(refine.reviewed_spam(text))

    def test_refine_preserves_geometry_and_links_immutable_parent(self):
        shard = source.Shard(0, 0, 'x.parquet', 150, 4, 2, 7, 'e' * 64)
        groups = [source.Group(i, i*2, 2) for i in range(2)]
        settings = {'frame_recipe':collect._sampling_plan(33, 2)}
        inside, = manifest.expected_frame(settings,shard)
        text = '今日は晴れました。温かい風が吹いてきました。'
        entries = [manifest.Entry.from_text(groups[inside].first_row, 0, 9, text)]
        def rows(n, columns):
            self.assertEqual(columns, ('text','url'))
            for r in range(n*2, n*2+2):
                yield r, {'text':text, 'url':'https://test.invalid'}
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp) / 'base'
            out = Path(temp) / 'out'
            digest = manifest.initialize(base, settings)
            policy = manifest.initialize(out, {'base_policy':digest})
            (out/'provenance').mkdir()
            with manifest.ShardManifest(base, shard, digest) as m:
                m.write_group(groups[inside], entries, visited_rows=2)
                self.assertFalse(refine.ready(base, digest, shard))
                m.mark_outside_frame([groups[1-inside]])
            self.assertTrue(refine.ready(base, digest, shard))
            with patch.object(source, 'open_shard', return_value=nullcontext(SimpleNamespace(groups=groups, rows=rows))):
                result = refine.refine_shard(base,out,settings,policy,shard)
            self.assertEqual((result['refined']['sentences'],result['refined']['outside_frame_rows']),(1,2))
            with patch.object(source,'open_shard',side_effect=AssertionError):
                self.assertEqual(refine.refine_shard(base,out,settings,policy,shard), result)
            path = out/'provenance/000.json'
            receipt = json.loads(path.read_bytes())
            receipt['base']['logical_sha256'] = '0'*64
            path.write_text(json.dumps(receipt))
            with self.assertRaisesRegex(ValueError,'provenance'):
                refine.refine_shard(base,out,settings,policy,shard)

    def test_same_campaign_layout_needs_reviewed_host_and_corroboration(self):
        text = '> この町で相談できます。銀行系の窓口です。即日融資を申し込みました。ローンの相談です。'
        parts = list(refine.passage_methods.source_fragments(text))
        url = 'https://campaign.invalid/area'
        with patch.object(refine, 'LENDING_HOST_SHA256', refine.hashlib.sha256(b'campaign.invalid').hexdigest()):
            self.assertTrue(refine.reviewed_campaign(url, parts, set()))
            self.assertFalse(refine.reviewed_campaign(url, parts, {0}))
            self.assertFalse(refine.reviewed_campaign('https://diary.invalid', parts, set()))
            self.assertFalse(refine.reviewed_campaign('https://[', parts, set()))


if __name__ == '__main__':
    unittest.main()
