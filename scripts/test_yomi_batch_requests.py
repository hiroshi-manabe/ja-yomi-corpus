import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from yomi_api_cache import APIQueryCache, CHAT_ENDPOINT, chat_query
from yomi_batch_requests import BatchPending, BatchRequests
from yomi_privacy_intake import PROMPT, classify
from run_yomi_batch import transport_for_tick


class BatchRequestTest(unittest.TestCase):
    def test_privacy_typo_retries_have_stable_keys_across_ticks(self):
        with TemporaryDirectory() as scratch:
            root = Path(scratch)
            cache = APIQueryCache(root / "cache.sqlite3")
            ids = ["73659", "73660", "73661"]
            data = dict(document="対象文", marked_ids=ids)
            saved = {}

            def tick():
                transport = BatchRequests(root / "jobs")
                transport.responses.update(saved)
                with transport_for_tick(transport):
                    try:
                        return classify(data, ids, PROMPT, ("KEEP", "EXCLUDE"), cache)
                    except BatchPending:
                        request, = transport.pending.values()
                        self.assertEqual(json.loads(request["body"]["messages"][-1]["content"]), data)
                        return request["custom_id"]

            for wrong_id in ("736ana60", "7366O", "73660"):
                key = tick()
                self.assertEqual(key, tick())
                self.assertNotIn(key, saved)
                answer = {"73659": "KEEP", wrong_id: "EXCLUDE", "73661": "KEEP"}
                choice = dict(finish_reason="stop", message=dict(content=json.dumps(answer)))
                saved[key] = dict(choices=[choice], usage={})
            labels, call = tick()
            self.assertEqual(labels, answer)
            self.assertFalse(call["cached"])
            self.assertTrue(tick()[1]["cached"])

    def test_finished_batch_replays_into_existing_validated_cache(self):
        with TemporaryDirectory() as scratch:
            root = Path(scratch)
            cache = APIQueryCache(root / "cache.sqlite3")
            directory = root / "jobs"
            calls = []

            def api(path, **kwargs):
                calls.append(path)
                if path == "/v1/files":
                    return b'{"id":"file-input"}'
                if path == "/v1/batches":
                    return b'{"id":"batch-test"}'
                if path == "/v1/batches/batch-test":
                    return b'{"status":"completed","output_file_id":"file-output"}'
                pending_path, = directory.glob("*/input.jsonl")
                request = json.loads(pending_path.read_bytes())
                return json.dumps(dict(custom_id=request["custom_id"],
                                       response=dict(status_code=200, body={"value": "OK"}))).encode()

            transport = BatchRequests(directory, api)
            body = {"model": "model-test"}
            with self.assertRaises(BatchPending):
                transport(CHAT_ENDPOINT, body)
            transport.submit_pending()
            self.assertEqual(calls, ["/v1/files", "/v1/batches"])
            resumed = BatchRequests(directory, api)
            self.assertFalse(resumed.collect())
            with transport_for_tick(resumed):
                self.assertEqual(chat_query(cache, body, lambda value: value["value"]), ("OK", False))
                self.assertEqual(chat_query(cache, body, lambda value: value["value"]), ("OK", True))
            self.assertEqual(calls, ["/v1/files", "/v1/batches", "/v1/batches/batch-test", "/v1/files/file-output/content"])

    def test_noncached_requests_are_scoped_to_the_document(self):
        with TemporaryDirectory() as scratch:
            batch = BatchRequests(Path(scratch))
            for document in (1, 2, 1):
                batch.begin_document(document)
                with self.assertRaises(BatchPending):
                    batch(CHAT_ENDPOINT, {"model": "model-test"}, repeat=True)
            self.assertEqual(len(batch.pending), 2)


if __name__ == "__main__":
    unittest.main()
