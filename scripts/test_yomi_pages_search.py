import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from yomi_pages_search import build_search_index


class PagesSearchTest(unittest.TestCase):
    def test_search_shards_keep_exact_units_and_drop_removed_text(self):
        with TemporaryDirectory() as directory:
            bundle = Path(directory)
            documents = bundle / "documents"
            documents.mkdir()

            def write(number, sentences):
                (documents / f"{number}.json").write_text(json.dumps({"sentences": sentences}), encoding="utf-8")

            face = dict(number=3, status="draft", text="ゃ(ρ_-)顔", units=[
                dict(surface="ゃ", reading=None), dict(surface="(ρ_-)", reading="カオモジ"),
                dict(surface="顔", reading="ガオ")])
            write(1, [face, dict(number=4, status="excluded", text="excluded")])
            write(257, [dict(number=5, status="skip_human", text="skipped")])
            write(258, [dict(number=6, status="draft", text="pending")])
            index = {"documents": [dict(number=1, state="completed"), dict(number=257, state="completed"),
                                   dict(number=258, state="bulk")]}
            build_search_index(bundle, index)
            text, tokens = (index["search_shards"][layer] for layer in ("text", "tokens"))

            def read(path):
                return json.loads((bundle / path).read_bytes())

            self.assertEqual(read(text[0]), [[1, [[3, "ゃ(ρ_-)顔"]]]])
            self.assertEqual(read(text[1]), [[257, [[5, "skipped"]]]])
            self.assertEqual(read(tokens[0]), [[1, [[3, [["ゃ", None], ["(ρ_-)", "カオモジ"], ["顔", "ガオ"]]]]]])
            self.assertEqual(read(tokens[1]), [[257, []]])

            face["units"][-1]["reading"] = "カオ"
            write(1, [face])
            build_search_index(bundle, index)
            self.assertEqual(index["search_shards"]["text"], text)
            self.assertNotEqual(index["search_shards"]["tokens"][0], tokens[0])
            self.assertEqual(index["search_shards"]["tokens"][1], tokens[1])
            self.assertFalse((bundle / tokens[0]).exists())

            index["documents"][0]["state"] = "excluded"
            build_search_index(bundle, index)
            self.assertEqual(index["search_shards"]["text"], text[1:])
            self.assertFalse((bundle / text[0]).exists())


if __name__ == "__main__":
    unittest.main()
