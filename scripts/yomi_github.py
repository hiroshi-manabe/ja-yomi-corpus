"""Bound transient GitHub failures to a single scheduled worker tick."""
import errno
from http.client import IncompleteRead
import re
import socket
import subprocess
import sys
import time
from urllib.error import HTTPError, URLError


class GitHubUnavailable(Exception):
    pass


_NETWORK = re.compile(
    r"could not resolve host|temporary failure in name resolution|no such host|"
    r"connection (?:reset|closed|refused|timed out)|operation timed out|"
    r"network is unreachable|no route to host|broken pipe|remote end hung up|"
    r"i/o timeout|tls handshake timeout|unexpected eof|: eof\b|timeout awaiting response headers", re.I)
_HTTP = re.compile(r"\bHTTP(?:/\S+)?\s+(\d{3})\b|returned error: (\d{3})\b", re.I)


def transient_reason(error):
    if isinstance(error, HTTPError):
        if error.code == 403 and error.headers and (error.headers.get("Retry-After") or
                                                    error.headers.get("X-RateLimit-Remaining") == "0"):
            return "rate limit"
        status = error.code
    elif isinstance(error, subprocess.CalledProcessError):
        message = error.stderr or ""
        if isinstance(message, bytes):
            message = message.decode(errors="replace")
        if re.search(r"rate limit exceeded", message, re.I):
            return "rate limit"
        match = _HTTP.search(message)
        if not match:
            network = _NETWORK.search(message)
            return network.group() if network else None
        status = int(match[1] or match[2])
    else:
        if isinstance(error, URLError):
            error = error.reason
        if isinstance(error, OSError) and error.errno in (errno.ENETUNREACH, errno.EHOSTUNREACH, errno.ENETDOWN):
            return error.strerror
        if isinstance(error, (ConnectionError, TimeoutError, socket.gaierror,
                              IncompleteRead, subprocess.TimeoutExpired)):
            return type(error).__name__
        return None
    if status == 429:
        return "rate limit"
    if status == 408 or 500 <= status < 600:
        return f"HTTP {status}"


def github(label, operation, *, retry=True):
    for attempt in range(3):
        try:
            return operation()
        except (OSError, IncompleteRead, subprocess.SubprocessError) as error:
            reason = transient_reason(error)
            if not reason:
                if isinstance(error, subprocess.CalledProcessError) and error.stderr:
                    stderr = error.stderr
                    print(stderr.decode(errors="replace") if isinstance(stderr, bytes) else stderr,
                          file=sys.stderr, flush=True)
                raise
            if not retry or attempt == 2 or reason == "rate limit":
                raise GitHubUnavailable(f"{label} ({reason})") from error
            delay = 2 ** attempt
            print(f"{label} ({reason}), retrying in {delay}s", file=sys.stderr, flush=True)
            time.sleep(delay)


def run_scheduled(main):
    try:
        main()
    except GitHubUnavailable as error:
        print(f"{error}, deferring until the next scheduled run", file=sys.stderr, flush=True)
