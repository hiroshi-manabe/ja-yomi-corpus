import unittest

from review_selection_sample import audit_frame, frames, sample_fragments


class TestReviewDraw(unittest.TestCase):
    def test_reference_blocks_are_disjoint(self):
        frame = audit_frame(2026111921)
        self.assertEqual(len(set(frame)), 384)
        self.assertFalse(any(set(frame).intersection(prior) for prior in frames()))
        self.assertEqual(frame, audit_frame(2026111921))

    def test_withheld_contact_never_enters_neighbor_or_rejected_draw(self):
        source = '朝は静かでした。窓を開けました。\nabc@example.jp\n窓からは海が見えました。外を歩きました。\nMENU'
        counts, samples = sample_fragments([(14, {'text': source})], 'hybrid', 17, 20)
        self.assertEqual(counts, {'retained': 4, 'rejected': 1})
        self.assertEqual(samples['rejected'][0]['text'], 'MENU')
        for group in samples.values():
            for item in group:
                self.assertEqual(source[item['start']:item['end']], item['text'])
                for field in ('before', 'text', 'after'):
                    self.assertNotIn('@', item[field])


if __name__ == '__main__':
    unittest.main()
