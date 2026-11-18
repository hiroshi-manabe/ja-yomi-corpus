"""Compare work-specific publisher age labels with the same archived FineWeb2 story body."""

import base64
import gzip
import hashlib
import html
import io
import re
import unicodedata
from datetime import datetime
from urllib.parse import urljoin, urlsplit

import requests


def plain(markup):
    return re.sub(
        r"\s+", "", unicodedata.normalize("NFKC", html.unescape(re.sub(r"<[^>]+>", "", markup)))
    )


def outline_tags(page):
    outline = re.search(
        r'<div\b[^>]*class=["\']workinfo-outline["\'][^>]*>.*?<ul>(.*?)</ul>', page, re.S | re.I
    )
    if not outline:
        outline = re.search(
            r'<div\b[^>]*class=["\']data-outline["\'][^>]*>\s*<h2\b[^>]*>.*?</h2>\s*<ul class=["\']outline-tags["\']>(.*?)</ul>',
            page,
            re.I | re.S,
        )
    if not outline:
        return []
    return [plain(s) for s in re.findall(r"<li\b[^>]*>(.*?)</li>", outline[1], re.I | re.S)]


def match_work(raw, source):
    page = raw.decode("utf-8-sig", errors="strict")
    title = re.search(r"<h1\b[^>]*>(.*?)</h1>", page, re.I | re.S)
    words = outline_tags(page)
    chapters = re.findall(
        r'<section\b(?=[^>]*(?:\bdata-text\b|\bid=["\']chapter[0-9]+["\']))[^>]*>(.*?)</section>',
        page,
        re.I | re.S,
    )
    if not chapters:
        article = re.search(
            r'<article\b[^>]*class=["\']contents-work["\'][^>]*>(.*?)</article>', page, re.S | re.I
        )
        if article:
            bare = re.sub(r"<(header|footer|nav)\b[^>]*>.*?</\1>", "", article[1], flags=re.S | re.I)
            bare = re.sub(
                r'<section\b[^>]*id=["\'](?:foreword|afterword)["\'][^>]*>.*?</section>',
                "",
                bare,
                flags=re.S | re.I,
            )
            chapters = re.findall(r"<p\b[^>]*>.*?</p>", bare, re.S | re.I)
    sections = [
        re.sub(r"<h[1-6]\b[^>]*>.*?</h[1-6]>", "", chapter, flags=re.I | re.S) for chapter in chapters
    ]
    if not words or not sections:
        return {"no_work_structure"}
    valid_ratings = {"全年齢対象", "児童向け", "少年向け", "青年向け", "成人向け"}
    ratings = set(words) & valid_ratings
    archive = plain(html.escape(source))
    # Test separated windows from chapter prose. Headings, reviews and navigation cannot qualify.
    tokens = []
    for section in sections:
        for paragraph in re.split(r"</p\s*>|<br\b[^>]*>", section, flags=re.I):
            part = plain(paragraph)
            for i in range(0, len(part) - 23, 24):
                window = part[i : i + 24]
                if window not in tokens and window in archive:
                    tokens.append(window)
            if len(tokens) >= 2:
                break
        if len(tokens) >= 2:
            break
    matched_title = bool(title and plain(title[1]) and plain(title[1]) in archive)
    if len(tokens) < 2 and not (len(tokens) == 1 and matched_title):
        return {"no_body_match"}
    evidence = {"body_matched", "title_and_body_matched" if matched_title else "body_only_matched"}
    if len(ratings) == 1:
        evidence.add("rating_" + ratings.pop())
    else:
        evidence.add("rating_unresolved")
    categories = {
        *"小説 随筆・エッセイ 随筆 エッセイ 詩 詩歌 短歌 俳句 戯曲".split(),
        *"恋愛 ファンタジー 児童文学 コメディ 青春 冒険 アクション ミステリー SF ホラー 時代・歴史".split(),
        *"掌編 短編 中編 長編".split(),
    }
    for word in set(words) & categories:
        evidence.add("tag_" + word)
    return evidence


def read_limited(response, maximum):
    response.raise_for_status()
    received = bytearray()
    for part in response.iter_content(65536):
        received.extend(part)
        if len(received) > maximum:
            raise ValueError("Publisher check exceeds its bounded size")
    return bytes(received)


def live(url):
    original = urlsplit(url)
    work = original.path.rstrip("/")
    next_url = url
    for _ in range(4):
        parts = urlsplit(next_url)
        if (
            parts.scheme not in {"http", "https"}
            or parts.hostname != "slib.net"
            or parts.path.rstrip("/") != work
        ):
            raise ValueError("Different work or publisher after redirect")
        with requests.get(next_url, stream=True, allow_redirects=False, timeout=(4, 12)) as response:
            if response.is_redirect:
                next_url = urljoin(next_url, response.headers["Location"])
                continue
            if response.status_code == 403 and parts.scheme == "http":
                next_url = parts._replace(scheme="https").geturl()
                continue
            return read_limited(response, 3_000_000)
    raise ValueError("Original publisher work did not resolve")


def historical(record, url):
    import json

    stamp = datetime.fromisoformat(record["date"].replace("Z", "+00:00")).strftime("%Y%m%d%H%M%S")
    dump = record["dump"]
    if not re.fullmatch(r"CC-MAIN-\d{4}-\d{2}", dump):
        return None
    with requests.get(
        f"https://index.commoncrawl.org/{dump}-index",
        params={"url": url, "output": "json"},
        stream=True,
        timeout=(4, 10),
    ) as response:
        if response.status_code == 404:
            return None
        entries = [json.loads(t) for t in read_limited(response, 100000).splitlines() if t]
    matches = [
        e
        for e in entries
        if e["url"] == url
        and e["timestamp"] == stamp
        and e["status"] == "200"
        and record["file_path"].endswith(e["filename"])
    ]
    if len(matches) != 1:
        return None
    (e,) = matches
    start, size = int(e["offset"]), int(e["length"])
    if not 0 < size <= 3_000_000 or not re.fullmatch(
        r"crawl-data/CC-MAIN-[a-zA-Z0-9/._-]+\.warc\.gz", e["filename"]
    ):
        return None
    with requests.get(
        "https://data.commoncrawl.org/" + e["filename"],
        headers={"Range": f"bytes={start}-{start + size - 1}"},
        stream=True,
        timeout=(4, 12),
    ) as response:
        if response.status_code != 206 or not response.headers.get("Content-Range", "").startswith(
            f"bytes {start}-{start + size - 1}/"
        ):
            return None
        stored = read_limited(response, size)
    with gzip.GzipFile(fileobj=io.BytesIO(stored)) as compressed:
        unpacked = compressed.read(4_000_001)
    if len(unpacked) > 4_000_000:
        return None
    header, _, remaining = unpacked.partition(b"\r\n\r\n")
    size = re.search(rb"(?mi)^Content-Length: (\d+)\r?$", header)
    if not size:
        return None
    _, _, body = remaining[: int(size[1])].partition(b"\r\n\r\n")
    if base64.b32encode(hashlib.sha1(body).digest()).decode() != e["digest"]:
        return None
    return body


def nearby_capture(record, url):
    day = datetime.fromisoformat(record["date"].replace("Z", "+00:00")).date()
    with requests.get(
        "https://archive.org/wayback/available",
        params={"url": url, "timestamp": day.strftime("%Y%m%d")},
        stream=True,
        timeout=(4, 10),
    ) as response:
        import json

        found = (
            json.loads(read_limited(response, 20000)).get("archived_snapshots", {}).get("closest", {})
        )
    if not found.get("available") or found.get("status") != "200":
        return None
    match = re.fullmatch(
        r"https?://web.archive.org/web/([0-9]{14})/(https?://[^ ]+)", found.get("url", "")
    )
    if not match:
        return None
    address, original = urlsplit(match[2]), urlsplit(url)
    if (
        address.hostname != original.hostname
        or address.path.rstrip("/") != original.path.rstrip("/")
        or address.query != original.query
    ):
        return None
    interval = abs((datetime.strptime(match[1], "%Y%m%d%H%M%S").date() - day).days)
    if interval > 366:
        return None
    endpoint = f"https://web.archive.org/web/{match[1]}id_/{match[2]}"
    with requests.get(endpoint, stream=True, allow_redirects=False, timeout=(4, 12)) as response:
        if response.status_code != 200:
            return None
        return interval, read_limited(response, 3_000_000)


def evaluate(url, record):
    counts = {"attempted"}
    for when, load in (
        ("publisher", lambda: live(url)),
        ("same_capture", lambda: historical(record, url)),
    ):
        try:
            raw = load()
            if raw is None:
                counts.add(when + "_unavailable")
                continue
            counts.add(when + "_received")
            evidence = match_work(raw, record["text"])
            counts.update(when + "_" + key for key in evidence)
        except (requests.RequestException, OSError, ValueError, EOFError):
            counts.add(when + "_unavailable")
    if "same_capture_body_matched" not in counts:
        try:
            found = nearby_capture(record, url)
            if found:
                interval, raw = found
                counts.add("nearby_capture_received")
                evidence = match_work(raw, record["text"])
                counts.update("nearby_capture_" + key for key in evidence)
                if "body_matched" in evidence:
                    counts.add(
                        "nearby_body_within_31_days" if interval <= 31 else "nearby_body_32_to_366_days"
                    )
        except (requests.RequestException, OSError, ValueError, EOFError):
            pass
    verified_ratings = set()
    for when in ("same_capture", "nearby_capture", "publisher"):
        prefix = when + "_rating_"
        for flag in sorted(counts):
            if flag.startswith(prefix) and flag != prefix + "unresolved":
                rating = flag.removeprefix(prefix)
                if not verified_ratings:
                    counts.update({"unique_best_" + when, "unique_best_rating_" + rating})
                verified_ratings.add(rating)
    if not verified_ratings:
        counts.add("unique_rating_unresolved")
    elif len(verified_ratings) > 1:
        counts.add("disagreement_between_matched_editions")
    return counts
