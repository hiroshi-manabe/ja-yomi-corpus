from base64 import b64encode
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock

from yomi_api_cache import APIQueryCache


class APIQueryCacheTest(unittest.TestCase):
    def test_exact_requests_reuse_validated_responses(self):
        with TemporaryDirectory() as directory:
            cache = APIQueryCache(Path(directory) / "requests.sqlite3")
            fetch = Mock(return_value={"answer": "yes"})
            parse = lambda response: response["answer"]
            self.assertEqual(cache.query("one", {"a": 1, "b": 2}, fetch, parse), ("yes", False))
            self.assertEqual(cache.query("one", {"b": 2, "a": 1}, fetch, parse), ("yes", True))
            self.assertEqual(cache.query("two", {"a": 1, "b": 2}, fetch, parse), ("yes", False))
            self.assertEqual(cache.query("one", {"a": 1, "b": 3}, fetch, parse), ("yes", False))
            self.assertEqual(fetch.call_count, 3)

            accept = Mock(side_effect=ValueError)
            with self.assertRaises(ValueError):
                cache.query("one", {"invalid": True}, fetch, accept)
            self.assertEqual(cache.query("one", {"invalid": True}, fetch, parse), ("yes", False))

    def test_file_stays_bounded_under_repeated_writes(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "requests.sqlite3"
            limit = 32 * 1024
            cache = APIQueryCache(path, max_bytes=limit)
            rng = Random(1)
            for i in range(30):
                response = dict(text=b64encode(rng.randbytes(3000)).decode())
                cache.query("one", {"i": i}, lambda: response, dict)
            self.assertLessEqual(path.stat().st_size, limit)
            self.assertEqual(cache.query("one", {"i": 29}, Mock(side_effect=AssertionError), dict),
                             (response, True))
            self.assertFalse(cache.query("one", {"i": 0}, lambda: response, dict)[1])
