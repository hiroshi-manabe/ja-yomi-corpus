import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import read_filter_sample as reader
import representative_filter_sample as sample


class CurrentContextTest(unittest.TestCase):
    def test_topics_and_long_neighbors_are_unmasked_in_both_decisions(self):
        text = (
            "小説では入院中の母を描きました。"
            + "原文の長い描写が続きます" * 8
            + "。裁判報道には容疑と判決が登場します。"
        )
        doc = {"text": text, "url": "https://example.test/book"}
        parts = list(sample.passage_methods.source_fragments(text))
        chosen = {"retained": [(2, 0)], "omitted": [(2, 2)]}
        meta = {
            "format": sample.FORMAT,
            "source_revision": sample.source.REVISION,
            "source_groups": [[1, 2]],
            "source_pages": 1,
            "source_rows_sha256": sample.fingerprint([2]),
            "draw": {arm: {"count": 1} for arm in chosen},
        }
        state = (meta, chosen, {2: (parts, set())})
        public, private = sample.result(state, {2: doc}, {"retained": ["usable"], "omitted": ["usable"]})
        self.assertGreater(len(parts[1].text), 70)
        for item in private["examples"]:
            self.assertIn(parts[1].text, (item["previous"], item["next"]))
        with (
            patch.object(sample, "sample_groups", return_value=[(1, 2)]),
            patch.object(sample, "read_originals", return_value=({2: doc}, {})),
        ):
            self.assertEqual(reader.recover(public, sample.fingerprint(public)), private)
            different = dict(public, context_sha256="0" * 64)
            with self.assertRaisesRegex(ValueError, "adjacent"):
                reader.recover(different, sample.fingerprint(different))

    def test_writing_requires_owner_only_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "sample.json"
            sample.private_output(path, b"data")
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            link = path.with_name("copy")
            link.symlink_to(path)
            with self.assertRaises(ValueError):
                sample.private_output(link, b"data")


if __name__ == "__main__":
    unittest.main()
