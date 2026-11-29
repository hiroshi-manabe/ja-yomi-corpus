"""Persist deferred annotation requests and advance OpenAI Batch jobs."""
from collections import defaultdict
from hashlib import sha256
import json
import os
from pathlib import Path
from threading import Lock, local
from urllib.parse import urlsplit
from urllib.request import Request, urlopen
from uuid import uuid4

from yomi_api_cache import json_bytes

API = "https://api.openai.com"
TERMINAL = {"completed", "failed", "expired", "cancelled"}


class BatchPending(BaseException):
    """Suspend a pipeline attempt without turning the wait into an annotation error."""


def save(path, value):
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_bytes(value)
    temp.replace(path)


def api_call(path, *, data=None, content_type="application/json", idempotency=None):
    key = os.environ.get("OPENAI_API_KEY") or (Path.home() / ".api-keys/openai/api-key.txt").read_text().strip()
    headers = {"Authorization": f"Bearer {key}", "Content-Type": content_type}
    if idempotency is not None:
        headers["Idempotency-Key"] = idempotency
    with urlopen(Request(API + path, data=data, headers=headers), timeout=60) as response:
        return response.read()


class BatchRequests:
    def __init__(self, directory, api=api_call):
        self.directory = directory
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.api = api
        self.pending, self.responses, self.failures = {}, {}, defaultdict(int)
        self.jobs = sorted(p for p in directory.iterdir() if p.is_dir() and not p.name.startswith("."))
        self.lock, self.thread = Lock(), local()

    def begin_document(self, document):
        self.thread.document = document
        self.thread.attempts = defaultdict(int)

    def __call__(self, endpoint, body, *, repeat=False):
        url = urlsplit(endpoint).path
        key = sha256(json_bytes([url, body])).hexdigest()
        if repeat:
            attempts = self.thread.attempts
            number = attempts[key]
            attempts[key] += 1
            key = sha256(json_bytes([key, self.thread.document, number])).hexdigest()
        with self.lock:
            if key in self.responses:
                return self.responses[key]
            if self.failures[key] >= 3:
                raise RuntimeError(f"Batch request {key[:12]} failed three times. See local batch error files.")
            self.pending.setdefault(key, dict(custom_id=key, method="POST", url=url, body=body))
        raise BatchPending()

    def _submit(self, job, metadata):
        if "input" not in metadata:
            boundary = "yomi-" + uuid4().hex
            prefix = (f'--{boundary}\r\nContent-Disposition: form-data; name="purpose"\r\n\r\nbatch\r\n'
                      f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="input.jsonl"\r\n'
                      'Content-Type: application/jsonl\r\n\r\n').encode()
            form = prefix + (job / "input.jsonl").read_bytes() + f"\r\n--{boundary}--\r\n".encode()
            metadata["input"] = json.loads(self.api("/v1/files", data=form,
                content_type=f"multipart/form-data; boundary={boundary}", idempotency=job.name + "-file"))["id"]
            save(job / "job.json", json_bytes(metadata))
        if "batch" not in metadata:
            body = dict(input_file_id=metadata["input"], endpoint=metadata["endpoint"], completion_window="24h",
                        metadata={"job": job.name, "purpose": "ja-yomi-annotation"})
            metadata["batch"] = json.loads(self.api("/v1/batches", data=json_bytes(body), idempotency=job.name))["id"]
            save(job / "job.json", json_bytes(metadata))
            print("Submitted", metadata["batch"], metadata["model"], metadata["endpoint"], metadata["count"], flush=True)

    def collect(self):
        """Return true when a submitted wave is still in progress."""
        active = False
        for job in self.jobs:
            metadata = json.loads((job / "job.json").read_bytes())
            self._submit(job, metadata)
            status_path = job / "status.json"
            status = json.loads(status_path.read_bytes()) if status_path.exists() else {}
            if status.get("status") not in TERMINAL:
                status = json.loads(self.api("/v1/batches/" + metadata["batch"]))
                save(status_path, json_bytes(status))
                print(metadata["batch"], status["status"], status.get("request_counts", {}), flush=True)
            if status["status"] not in TERMINAL:
                active = True
                continue
            for label in ("output", "error"):
                path = job / f"{label}.jsonl"
                if not path.exists():
                    file_id = status.get(f"{label}_file_id")
                    save(path, self.api(f"/v1/files/{file_id}/content") if file_id else b"")
            expected = {json.loads(line)["custom_id"] for line in (job / "input.jsonl").read_bytes().splitlines()}
            succeeded = set()
            for line in (job / "output.jsonl").read_bytes().splitlines():
                item = json.loads(line)
                key, response = item["custom_id"], item.get("response") or {}
                if key not in expected or key in succeeded:
                    raise ValueError("Batch output contains an unknown or duplicate request ID")
                if response.get("status_code") == 200:
                    self.responses[key] = response["body"]
                    succeeded.add(key)
            for key in expected - succeeded:
                self.failures[key] += 1
            if expected - succeeded and not succeeded and status["status"] == "failed" and status.get("errors"):
                raise RuntimeError(f"Batch validation failed. See {status_path}")
        return active

    def submit_pending(self):
        groups = defaultdict(list)
        for request in self.pending.values():
            groups[request["url"], request["body"]["model"]].append(request)
        for (endpoint, model), items in sorted(groups.items()):
            suffix = sha256(str(self.directory.resolve()).encode()).hexdigest()[:12]
            job = self.directory / f"{len(self.jobs) + 1:04d}-{suffix}"
            staged = self.directory / f".staged-{job.name}"
            staged.mkdir(mode=0o700, exist_ok=True)
            save(staged / "input.jsonl", b"".join(json_bytes(item) + b"\n" for item in items))
            metadata = dict(endpoint=endpoint, model=model, count=len(items))
            save(staged / "job.json", json_bytes(metadata))
            staged.rename(job)
            self.jobs.append(job)
            self._submit(job, metadata)
