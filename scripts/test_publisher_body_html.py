"""Synthetic markup-only fixtures. No source page or retained sentence is used."""
import json
import unittest

from publisher_body_html import classify, classify_with_regions

A = '甲' * 12
B = '乙' * 12
C = '丙' * 12
D = '丁' * 12


class PublisherBodyHTMLTest(unittest.TestCase):
    def test_publisher_markers_and_exact_normalization(self):
        for kind, tag in [
            ('kakuyomu-episode', 'div class="widget-episodeBody js-foo"'),
            ('hameln', 'div id="honbun"'),
            ('alphapolis', 'div id="novelBody"'),
            ('aozora', 'div class="main_text"'),
            ('novel18', 'div id="novel_honbun"'),
            ('syosetu-other', 'div class="p-novel__text"'),
            ('hoshizora-work', 'section id="chapter12" data-text'),
        ]:
            with self.subTest(kind=kind):
                html = f'<{tag}><p>{A[:6]}　\n<span>{A[6:]}</span>！</p></{tag.split()[0]}>'
                self.assertEqual(classify(kind, html, [A, A + '！', A + '!', A[:11] + '。', A]),
                                 ('marked', ['body', 'body', 'absent', 'short', 'body']))
        self.assertEqual(classify('hameln', f'<div id="honbun-extra">{A}</div>', [A]),
                         ('no_marked_body', ['outside_body']))
        self.assertEqual(classify('estar', f'<article><main>{B}</main></article>', [B]),
                         ('no_marked_body', ['outside_body']))

    def test_ruby_markup_is_transparent_but_other_hidden_gaps_are_not(self):
        html = (f'<div id="honbun">{A[:6]}<ruby>{A[6:9]}<rp>(</rp><rt>{B}</rt><rp>)</rp></ruby>'
                f'{A[9:]}<br>{C[:6]}<span hidden>{D}</span>{C[6:]}<style>{D}</style>'
                f'<span style="color: red; display: none !important">{D}</span></div>')
        self.assertEqual(classify('hameln', html, [A, B, C, D]),
                         ('marked', ['body', 'absent', 'absent', 'absent']))

    def test_separate_regions_keep_navigation_distinct_from_unmarked_material(self):
        html = (f'<head><title>{D}</title></head><div id="honbun"><nav>{A}</nav>'
                f'<div role="alert">{A}</div><header><h2>{B}</h2></header><p>{C}</p>'
                f'<script>{D}</script></div><p>{B}</p><footer>{C}</footer>')
        self.assertEqual(classify_with_regions('hameln', html, [A, B, C, D]),
                         ('marked', ['outside_body', 'outside_body', 'body', 'absent'],
                          ['known_ui', 'unmarked', 'body', 'none']))
        mixed = f'<nav>{A}</nav><p>{A}</p><div class="notice">{D}</div>'
        self.assertEqual(classify_with_regions('hameln', mixed, [A, D]),
                         ('no_marked_body', ['outside_body', 'outside_body'], ['unmarked', 'known_ui']))

    def test_no_crossing_disjoint_containers_or_title_inside_body(self):
        html = (f'<div id="honbun">{A[:6]}<h2>{B}</h2>{A[6:]}</div>'
                f'<div id="honbun">{C[:6]}</div><div id="honbun">{C[6:]}</div>')
        self.assertEqual(classify('hameln', html, [A, B, C]), ('marked', ['absent', 'outside_body', 'absent']))

    def test_marked_title_inside_an_episode_is_outside_the_prose(self):
        html = f'<div class="widget-episodeBody"><div class="widget-episodeTitle">{A}</div>{B}</div>'
        self.assertEqual(classify_with_regions('kakuyomu-episode', html, [A, B]),
                         ('marked', ['outside_body', 'body'], ['unmarked', 'body']))

    def test_narou_author_notes_are_not_main_body(self):
        html = (f'<div class="p-novel__text p-novel__text--preface">{A}</div>'
                f'<div class="p-novel__text">{B}</div>'
                f'<div class="p-novel__text p-novel__text--afterword">{C}</div>')
        self.assertEqual(classify('novel18-short', html, [A, B, C]), ('marked', ['outside_body', 'body', 'outside_body']))

    def test_only_single_typed_plaintext_article_body_can_supply_structured_fallback(self):
        def script(data):
            return '<script type="application/ld+json">' + json.dumps(data, ensure_ascii=False) + '</script>'
        chapter = {'@type': ['https://schema.org/Chapter'], 'articleBody': A, 'description': B}
        irrelevant = {'@type': 'WebPage', 'articleBody': B}
        self.assertEqual(classify('estar', '<head>' + script({'@graph': [irrelevant, chapter]}) + '</head>', [A, B]),
                         ('marked', ['body', 'absent']))
        for node in [irrelevant, {'@type': 'Novel', 'description': A}, {'@type': 'Novel', 'articleBody': f'<p>{A}</p>'},
                     {'relatedLink': chapter}, {'@type': 'https://example.net/Chapter', 'articleBody': A}]:
            self.assertEqual(classify('estar', script(node), [A]), ('no_marked_body', ['absent']))
        other = {'@type': 'Novel', 'articleBody': B}
        self.assertEqual(classify('estar', script([chapter, other]), [A, B]), ('no_marked_body', ['absent', 'absent']))
        self.assertEqual(classify('hameln', f'{script(chapter)}<div id="honbun">{B}</div>', [A, B]),
                         ('marked', ['absent', 'body']))


if __name__ == '__main__':
    unittest.main()
