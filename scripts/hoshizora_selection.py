"""Verify a reviewed occurrence in an archived author-submitted Hoshizora Bunko work."""

import base64
import hashlib
import io
import re
import time
import urllib.error
import urllib.request
import zipfile
from email.utils import parsedate_to_datetime
from functools import lru_cache


REVIEW_SHA256 = '163ea798341f339b4cd8c670f1267bcfdb3eb836ed708ae2ea3f106bd2da19ee'


def _sha(raw):
    return hashlib.sha256(raw).hexdigest()


def fetch_publication(address, limit):
    request = urllib.request.Request(address, headers={'User-Agent': 'Mozilla/5.0 (ja-yomi-corpus source replay)'})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                raw = response.read(limit + 1)
        except urllib.error.HTTPError as error:
            if error.code != 429 or attempt == 2:
                raise
            retry_after = error.headers.get('Retry-After')
            if not retry_after:
                delay = 60
            elif retry_after.isdigit():
                delay = int(retry_after)
            else:
                try:
                    delay = max(0, parsedate_to_datetime(retry_after).timestamp() - time.time())
                except (ValueError, OverflowError, TypeError):
                    delay = 60
            if delay > 120:
                raise
            error.close()
            time.sleep(delay)
            continue
        if len(raw) > limit:
            raise ValueError('Unexpected source size in publication replay')
        return raw


# A combined publisher check followed by reference resolution uses the same
# dated bytes. Current EPUBs and cross-publications are fetched independently.
archived_publication = lru_cache(maxsize=2)(fetch_publication)
# Retain the entry point used by the original in-source literary-rating diagnostic.
_fetch = fetch_publication


def _occurrence(raw, span, digest):
    source = raw.decode('utf-8')
    start, end = span['start'], span['end']
    left, right = span['byte_start'], span['byte_end']
    if not (0 < start < end <= len(source) and 0 < left < right <= len(raw)):
        raise ValueError('Hoshizora occurrence outside original source')
    surface = source[start:end]
    if (raw[:left].decode() != source[:start] or raw[left:right].decode() != surface
            or hashlib.blake2b(surface.encode(), digest_size=16).hexdigest() != digest
            or not re.fullmatch(r'[^<>。！？\s]+。', surface)):
        raise ValueError('Hoshizora sentence or original offsets differ')
    before, after = source[:start], source[end:]
    if not (re.search(r'<(?:p|br\s*/?)>$', before) and after.startswith('</p>')):
        raise ValueError('Hoshizora sentence does not occupy the reviewed complete line')
    begin, finish = source.rfind('<p>', 0, start), source.find('</p>', end)
    if begin < 0 or finish < 0 or _sha(source[begin + 3:finish].encode()) != span['paragraph_sha256']:
        raise ValueError('Hoshizora surrounding paragraph differs')
    return surface


def _check_html(raw, work):
    if (len(raw) != work['original_bytes'] or _sha(raw) != work['html_sha256']
            or base64.b32encode(hashlib.sha1(raw).digest()).decode() != work['cdx_sha1_base32']):
        raise ValueError('Hoshizora archival payload differs from its SHA-256 or CDX record')
    source = raw.decode('utf-8')
    panel = re.search(r'<div class="outline-license">(.*?)</div>', source, re.S)
    if not panel or not all(marker in panel[1] for marker in (
            '<strong>Public Domain</strong>', '自由に複製、改変・翻案、配布',
            'href="https://creativecommons.org/publicdomain/zero/1.0/deed.ja" rel="license"')):
        raise ValueError('Missing the work-specific CC0 dedication')
    if not all(marker in source for marker in (
            f"<h1>{work['title']}</h1>", 'href="/a/{}/" rel="author"'.format(work['author_id']),
            'alt="{}"'.format(work['author']), '<li>恋愛</li>', '<li>成人向け</li>',
            '小学5年から51歳', '和美も同じ51歳')):
        raise ValueError('Missing Hoshizora work, author, register or character evidence')
    span = work['span']
    section_tag = '<section id="chapter{}" data-text>'.format(span['chapter'])
    section = re.search(re.escape(section_tag) + r'.*?</section>', source, re.S)
    if not section or not (section.start() < span['start'] < span['end'] < section.end()):
        raise ValueError('Hoshizora passage is outside the reviewed chapter')
    return _occurrence(raw, span, span['digest'])


def resolve(work):
    origin = f"https://slib.net/{work['work_id']}"
    capture = f"https://web.archive.org/web/{work['archive_timestamp']}id_/{origin}"
    surface = _check_html(archived_publication(capture, 200_000), work)
    span = work['span']
    return {'origin': 'hoshizora-bunko', 'work_id': work['work_id'], 'source_url': origin, 'start': span['start'],
            'end': span['end'], 'digest': span['digest'], 'surface': surface}


def check_publisher(work):
    """Cross-check the dated EPUB edition separately from replaying the permanent archival capture."""
    edition = work['publisher_epub_confirmation']
    packed = fetch_publication(f"https://slib.net/{work['work_id']}.epub", 1_000_000)
    if _sha(packed) != edition['epub_sha256']:
        raise ValueError('The publisher EPUB no longer matches the edition checked at selection')
    with zipfile.ZipFile(io.BytesIO(packed)) as archive:
        chapter = archive.read(edition['member'])
    if _sha(chapter) != edition['member_sha256']:
        raise ValueError('Publisher chapter digest mismatch')
    _occurrence(chapter, edition, work['span']['digest'])
