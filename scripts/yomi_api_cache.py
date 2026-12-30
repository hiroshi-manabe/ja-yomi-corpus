"""A bounded local cache for validated API responses."""

from contextlib import closing
from hashlib import sha256
import json
import os
from pathlib import Path
import sqlite3
from time import time_ns
from urllib.request import Request, urlopen
import zlib

CACHE_DIR = Path(__file__).resolve().parents[1] / "local-data/cache"
CACHE_PATH = CACHE_DIR / "api-queries.sqlite3"
CHAT_ENDPOINT = "https://api.openai.com/v1/chat/completions"
RESPONSES_ENDPOINT = "https://api.openai.com/v1/responses"
MAX_BYTES = 64 * 1024 * 1024
VALIDATION_RETRIES = 2
batch_transport = None


def _validated(fetch, parse, retries):
    """Retry only a rejected answer. Fetch errors and BatchPending must propagate."""
    response = fetch()
    for attempt in range(1, retries + 1):
        try:
            return response, parse(response)
        except ValueError:
            response = fetch(attempt)
    return response, parse(response)


def _retry_body(body, attempt):
    # Batch keys hash the body. The same attempt must replay after a worker restart.
    hint = f"\nValidation retry {attempt}. Follow the requested format exactly and preserve all requested IDs."
    if "messages" in body:
        first, *rest = body["messages"]
        return {**body, "messages": [{**first, "content": first["content"] + hint}, *rest]}
    return {**body, "instructions": body.get("instructions", "") + hint}


def json_bytes(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode()


def chat_text(response):
    """Require one complete answer before checking the stage-specific format."""
    choices = response.get("choices") if isinstance(response, dict) else None
    if not isinstance(choices, list) or len(choices) != 1 or not isinstance(choices[0], dict):
        raise ValueError("Expected one chat completion")
    choice = choices[0]
    message = choice.get("message")
    content = message.get("content") if isinstance(message, dict) else None
    if choice.get("finish_reason") != "stop" or not isinstance(content, str):
        raise ValueError("Incomplete chat completion")
    return content


def chat_json(response):
    return json.loads(chat_text(response))


def response_parts(response):
    """Extract text and search calls from a completed Responses API result."""
    output = response.get("output") if isinstance(response, dict) else None
    if not isinstance(output, list) or response.get("status") != "completed":
        raise ValueError("Incomplete Responses API result")
    parts, calls = [], []
    for item in output:
        if not isinstance(item, dict):
            raise ValueError("Invalid response item")
        if item.get("type") == "web_search_call":
            action = item.get("action", {})
            if not isinstance(action, dict) or not isinstance(action.get("type", ""), str):
                raise ValueError("Invalid search action")
            calls.append(item)
        elif item.get("type") == "message":
            if not isinstance(item.get("content"), list):
                raise ValueError("Missing response content")
            for part in item["content"]:
                if isinstance(part, dict) and part.get("type") == "output_text":
                    if not isinstance(part.get("text"), str):
                        raise ValueError("Invalid response text")
                    annotations = part.get("annotations", [])
                    if not isinstance(annotations, list) or any(
                            not isinstance(a, dict) or not isinstance(a.get("type"), str)
                            or not isinstance(a.get("url", ""), str) for a in annotations):
                        raise ValueError("Invalid response annotations")
                    parts.append(part)
    return parts, calls


class APIQueryCache:
    def __init__(self, path=CACHE_PATH, *, max_bytes=MAX_BYTES):
        if max_bytes < 32 * 1024:
            raise ValueError("API cache must allow at least 32 KiB")
        self.path = path
        self.max_bytes = max_bytes
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with closing(self.connect()) as db:
            db.execute("PRAGMA auto_vacuum = FULL")
            db.execute("""CREATE TABLE IF NOT EXISTS responses (
                key BLOB PRIMARY KEY, payload BLOB NOT NULL, touched INTEGER NOT NULL
            ) WITHOUT ROWID""")
            db.execute("CREATE INDEX IF NOT EXISTS responses_touched ON responses(touched)")
            with db:
                self.prune(db)

    def connect(self):
        return sqlite3.connect(self.path, timeout=30)

    def prune(self, db):
        page_size = db.execute("PRAGMA page_size").fetchone()[0]
        while True:
            pages = db.execute("PRAGMA page_count").fetchone()[0]
            free_pages = db.execute("PRAGMA freelist_count").fetchone()[0]
            if (pages - free_pages) * page_size <= self.max_bytes:
                return
            count = db.execute("SELECT count(*) FROM responses").fetchone()[0]
            if not count:
                return
            db.execute("DELETE FROM responses WHERE key IN (SELECT key FROM responses ORDER BY touched LIMIT ?)",
                       (max(1, min(128, count // 8)),))

    def query(self, endpoint, body, fetch, parse, *, cacheable=None, validation_retries=0):
        key = sha256(endpoint.encode() + b"\0" + json_bytes(body)).digest()
        with closing(self.connect()) as db, db:
            hit = db.execute("SELECT payload FROM responses WHERE key = ?", (key,)).fetchone()
            if hit:
                try:
                    parsed = parse(json.loads(zlib.decompress(hit[0])))
                except (ValueError, zlib.error):
                    db.execute("DELETE FROM responses WHERE key = ?", (key,))
                else:
                    db.execute("UPDATE responses SET touched = ? WHERE key = ?", (time_ns(), key))
                    return parsed, True

        response, parsed = _validated(fetch, parse, validation_retries)
        if cacheable is None or cacheable(parsed):
            payload = zlib.compress(json_bytes(response))
            if len(payload) <= min(self.max_bytes // 4, 1024 * 1024):
                with closing(self.connect()) as db, db:
                    db.execute("INSERT OR IGNORE INTO responses VALUES (?, ?, ?)", (key, payload, time_ns()))
                    self.prune(db)
        return parsed, False


def chat_query(cache, body, parse, *, timeout=90, cacheable=None, use_cache=True,
               validation_retries=VALIDATION_RETRIES):
    return _api_query(cache, CHAT_ENDPOINT, body, parse, timeout=timeout, cacheable=cacheable,
                      use_cache=use_cache, validation_retries=validation_retries)


def responses_query(cache, body, parse, *, timeout=90, cacheable=None, validation_retries=VALIDATION_RETRIES):
    return _api_query(cache, RESPONSES_ENDPOINT, body, parse, timeout=timeout, cacheable=cacheable,
                      validation_retries=validation_retries)


def _api_query(cache, endpoint, body, parse, *, timeout, cacheable, validation_retries, use_cache=True):
    def fetch(attempt=0):
        request = _retry_body(body, attempt) if attempt else body
        if batch_transport is not None:
            return batch_transport(endpoint, request, repeat=not use_cache)
        key = os.environ.get("OPENAI_API_KEY") or (Path.home() / ".api-keys/openai/api-key.txt").read_text().strip()
        req = Request(endpoint, data=json_bytes(request),
                      headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"})
        with urlopen(req, timeout=timeout) as response:
            return json.load(response)

    if not use_cache:
        return _validated(fetch, parse, validation_retries)[1], False
    return cache.query(endpoint, body, fetch, parse, cacheable=cacheable, validation_retries=validation_retries)
