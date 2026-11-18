import unittest

from passage_methods import Fragment
from privacy_screen import private_spans, public_fragment_mask


class PrivacyTests(unittest.TestCase):
    def test_disclosure_links_across_sentence_boundary(self):
        text = "架空名さんからの連絡です。先週、病院で診断を受けました。"
        spans = private_spans(text)
        self.assertTrue(spans)
        self.assertFalse(public_fragment_mask([Fragment(text, 0, len(text))], spans))

    def test_educational_text_and_contact(self):
        self.assertEqual(private_spans("精神科の歴史を学ぶ講座です。"), [])
        text = "連絡は nobody@example.invalid まで。"
        self.assertTrue(private_spans(text))
        self.assertFalse(public_fragment_mask([Fragment(text, 0, len(text))], private_spans(text)))

    def test_half_open_boundaries(self):
        items = [Fragment("あ", 0, 1), Fragment("い", 1, 2), Fragment("う", 2, 3)]
        self.assertEqual(public_fragment_mask(items, [(1, 2)]), {0, 2})
