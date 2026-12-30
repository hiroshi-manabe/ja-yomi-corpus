from base64 import b64encode
from io import BytesIO
import json
from os import environ
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from yomi_api_cache import APIQueryCache, chat_json, chat_query, responses_query


class APIQueryCacheTest(unittest.TestCase):
    @patch.dict(environ, {"OPENAI_API_KEY": "test"})
    @patch("yomi_api_cache.urlopen")
    def test_synchronous_retries_keep_the_original_cache_key(self, urlopen):
        def reply(content):
            choice = dict(finish_reason="stop", message=dict(content=content))
            return BytesIO(json.dumps(dict(choices=[choice])).encode())

        body = dict(messages=[dict(role="system", content="Classify"), dict(role="user", content="Test")])
        urlopen.side_effect = [reply(None), reply("{"), reply('{"1":"UNSURE"}')]
        with TemporaryDirectory() as directory:
            cache = APIQueryCache(Path(directory) / "cache.sqlite")
            self.assertEqual(chat_query(cache, body, chat_json), ({"1": "UNSURE"}, False))
            self.assertEqual(chat_query(cache, body, chat_json), ({"1": "UNSURE"}, True))
        requests = [json.loads(call.args[0].data) for call in urlopen.call_args_list]
        self.assertEqual(requests[0], body)
        self.assertEqual(len({r["messages"][0]["content"] for r in requests}), 3)
        self.assertTrue(all(r["messages"][1] == body["messages"][1] for r in requests))

    @patch("yomi_api_cache.batch_transport")
    def test_responses_retry_exhaustion_keeps_fallback_and_does_not_cache_failure(self, transport):
        body = dict(model="test", instructions="Look up", input="the same text")
        with TemporaryDirectory() as directory:
            cache = APIQueryCache(Path(directory) / "cache.sqlite")
            parse = Mock(side_effect=[ValueError("bad answer")] * 3 + ["UNVERIFIED"])
            transport.return_value = {}
            with self.assertRaisesRegex(ValueError, "bad answer"):
                responses_query(cache, body, parse)
            self.assertEqual(transport.call_count, 3)
            self.assertEqual(len({c.args[1]["instructions"] for c in transport.call_args_list}), 3)
            self.assertTrue(all(c.args[1]["input"] == body["input"] for c in transport.call_args_list))
            self.assertEqual(responses_query(cache, body, parse), ("UNVERIFIED", False))
            self.assertEqual(transport.call_count, 4)

    @patch("yomi_api_cache.batch_transport")
    def test_only_parser_validation_errors_trigger_new_requests(self, transport):
        body = dict(messages=[dict(role="system", content="Test")])
        for error in (ValueError("transport failure"), TimeoutError()):
            transport.side_effect = error
            with self.assertRaises(type(error)):
                chat_query(None, body, chat_json, use_cache=False)
            transport.assert_called_once()
            transport.reset_mock()
        transport.side_effect = None
        with self.assertRaises(TypeError):
            chat_query(None, body, Mock(side_effect=TypeError("bug")), use_cache=False)
        transport.assert_called_once()
        transport.reset_mock()
        parse = Mock(side_effect=[ValueError(), ValueError(), "OK"])
        self.assertEqual(chat_query(None, body, parse, use_cache=False), ("OK", False))
        self.assertEqual(transport.call_count, 3)
        self.assertTrue(all(c.kwargs["repeat"] for c in transport.call_args_list))

    @patch("yomi_api_cache.batch_transport", return_value={})
    def test_specialized_validator_can_own_its_retry_budget(self, transport):
        with self.assertRaises(ValueError):
            chat_query(None, {}, chat_json, use_cache=False, validation_retries=0)
        transport.assert_called_once()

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

    @patch.dict(environ, {"OPENAI_API_KEY": "test"})
    @patch("yomi_api_cache.urlopen")
    def test_uncached_request_bypasses_the_lookup_and_store(self, urlopen):
        urlopen.return_value = BytesIO(b'{"answer":"fresh"}')
        cache = Mock()
        answer = chat_query(cache, {}, lambda response: response["answer"], use_cache=False)
        self.assertEqual(answer, ("fresh", False))
        cache.query.assert_not_called()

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
