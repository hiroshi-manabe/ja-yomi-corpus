"""Review candidates that share a third-party reprint format on the same site."""

import gzip
import hashlib
import json
import re
import sqlite3
from collections import defaultdict
from functools import lru_cache
from pathlib import Path

from draw_spam_precision_audit import site_host
from word_salad_filter import normalize


FOOTER_CREDIT = re.compile(r"(?m)^(Source|掲載元|転載元|引用元):[ \t]*([^\n]{2,150})[ \t]*(?:\r?\n)?\Z")
HEADER_LINK = re.compile(r"(?m)^(記事のURLはこちら[→:]?|元の記事[→:]?)\s*(https?://[^\s]+)[ \t]*$")
BROADCAST_FOOTER = re.compile(r"(?m)^\[([^\n\]]{3,80})\][ \t]*(https?://[^\s]+)[ \t]*\Z")


def reprint_signature(raw, url):
    text = normalize(raw).strip()
    credit = FOOTER_CREDIT.search(text)
    if credit:
        body = text[:credit.start()].strip()
    elif (broadcast := BROADCAST_FOOTER.search(text)) and site_host(broadcast[2]) != site_host(url):
        body = text[:broadcast.start()].strip()
        if len(body) < 180 or body.count("。") < 3:
            return None
        return "broadcast-footer", broadcast[1], body[:160]
    elif (credit := HEADER_LINK.search(text[:350])) and text[:credit.start()].count("\n") <= 2:
        if site_host(credit[2]) == site_host(url):
            return None
        body = text[credit.end():].strip()
    else:
        return None
    if len(body) < 180 or body.count("。") < 3 and len(body.splitlines()) < 6:
        return None
    return credit[1], credit[2].strip(), body[:160]


class ReprintCampaignScreen:
    def __init__(self, archive_path):
        self.path = Path(archive_path).resolve()
        self.archive = sqlite3.connect(self.path.as_uri() + "?mode=ro", uri=True)

    def receipt(self):
        return {"sha256": {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                           for p in (self.path, Path(__file__))}}

    @lru_cache(maxsize=128)
    def peers(self, host):
        by_file = defaultdict(set)
        for row, filename in self.archive.execute(
                "SELECT row, file FROM pages WHERE host = ? ORDER BY row LIMIT 60", (host,)):
            by_file[filename].add(row)
        found = []
        for filename, rows in by_file.items():
            with gzip.open(filename, "rt", encoding="utf-8") as stream:
                for page in json.load(stream)["pages"]:
                    row = page["row"]
                    if row in rows and "record" in page:
                        record = page["record"]
                        if signature := reprint_signature(record["text"], record["url"]):
                            found.append((row, signature))
        return found

    def overlays(self, records):
        results = {}
        for row, record in records.items():
            if not (signature := reprint_signature(record["text"], record["url"])):
                continue
            wrapper, credit, lead = signature
            host = site_host(record["url"])
            if not host:
                continue
            matches = [(peer_credit, peer_lead) for peer, (template, peer_credit, peer_lead) in self.peers(host)
                       if row != peer and template == wrapper and lead != peer_lead]
            if any(other_credit != credit for other_credit, _ in matches) or len(set(matches)) >= 2:
                results[row] = [(0, len(record["text"]))]
        return results
