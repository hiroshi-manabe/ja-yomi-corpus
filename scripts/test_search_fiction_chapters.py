import unittest
from search_fiction_chapters import chapter_kind


class FictionPathsTest(unittest.TestCase):
    def test_chapters_and_catalog_pages_have_different_evidence(self):
        cases = {
            'https://www.aozora.gr.jp/cards/000001/files/123_456.html': 'aozora',
            'https://www.aozora.gr.jp/cards/000001/card123.html': None,
            'https://notaozora.gr.jp/cards/000001/files/123_456.html': None,
            'https://novel18.syosetu.com/n1234xx/4/': 'novel18',
            'https://novel18.syosetu.com/n1234xx/': 'novel18-short',
            'https://syosetu.org/novel/12345/4.html': 'hameln',
            'https://www.alphapolis.co.jp/novel/1234/5678/episode/55': 'alphapolis',
            'https://estar.jp/novels/1234': None}
        for url, expected in cases.items():
            with self.subTest(url=url):
                self.assertEqual(chapter_kind(url), expected)


if __name__ == '__main__':
    unittest.main()
