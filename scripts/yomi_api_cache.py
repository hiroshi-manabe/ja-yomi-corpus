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
batch_transport = None


def json_bytes(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode()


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

    def query(self, endpoint, body, fetch, parse, *, cacheable=None):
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

        response = fetch()
        parsed = parse(response)
        if cacheable is None or cacheable(parsed):
            payload = zlib.compress(json_bytes(response))
            if len(payload) <= min(self.max_bytes // 4, 1024 * 1024):
                with closing(self.connect()) as db, db:
                    db.execute("INSERT OR IGNORE INTO responses VALUES (?, ?, ?)", (key, payload, time_ns()))
                    self.prune(db)
        return parsed, False


def chat_query(cache, body, parse, *, timeout=90, cacheable=None, use_cache=True):
    return _api_query(cache, CHAT_ENDPOINT, body, parse, timeout=timeout, cacheable=cacheable, use_cache=use_cache)


def responses_query(cache, body, parse, *, timeout=90, cacheable=None):
    return _api_query(cache, RESPONSES_ENDPOINT, body, parse, timeout=timeout, cacheable=cacheable)


def _api_query(cache, endpoint, body, parse, *, timeout, cacheable, use_cache=True):
    def fetch():
        if batch_transport is not None:
            return batch_transport(endpoint, body, repeat=not use_cache)
        key = os.environ.get("OPENAI_API_KEY") or (Path.home() / ".api-keys/openai/api-key.txt").read_text().strip()
        req = Request(endpoint, data=json_bytes(body),
                      headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"})
        with urlopen(req, timeout=timeout) as response:
            return json.load(response)

    if not use_cache:
        return parse(fetch()), False
    return cache.query(endpoint, body, fetch, parse, cacheable=cacheable)
