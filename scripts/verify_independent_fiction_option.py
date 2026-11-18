"""Replay the optional 2013 novel receipt separately from any selection manifest."""

import argparse
import base64
import hashlib
import html
import io
import json
import re
import urllib.request
import zipfile
from pathlib import Path
from xml.etree import ElementTree


RECEIPT = Path(__file__).resolve().parents[1] / "docs/independent-fiction-option.json"


def download(url):
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (ja-yomi-corpus source review)"})
    with urllib.request.urlopen(request, timeout=60) as response:
        raw = response.read(2_000_001)
    if len(raw) > 2_000_000:
        raise ValueError("Unexpected edition size")
    return raw


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def checked_span(raw, span, digest):
    source = raw.decode("utf-8")
    start, end = span["start"], span["end"]
    left, right = span["byte_start"], span["byte_end"]
    center = source[start:end]
    if (not 0 < start < end < len(source) or not 0 < left < right < len(raw)
            or raw[:left] != source[:start].encode() or raw[left:right] != center.encode()
            or hashlib.blake2b(center.encode(), digest_size=16).hexdigest() != digest):
        raise ValueError("Original offsets or sentence fingerprint changed")
    before, after = source[:start], source[end:]
    if not re.search(r"<br\s*/?>　$", before) or not re.match(r"<br\s*/?>", after):
        raise ValueError("Sentence is no longer an entire indented line")
    opening = before.rfind("<p>")
    closing = source.find("</p>", end)
    if opening < 0 or closing < 0 or sha(source[opening + 3:closing].encode()) != span["paragraph_sha256"]:
        raise ValueError("Surrounding paragraph differs")
    return center


def html_chapters(source):
    chapters = []
    for number, section in re.findall(r'<section\b[^>]*\bid="chapter(\d+)"[^>]*>(.*?)</section>', source, re.S):
        if int(number) != len(chapters) + 1:
            raise ValueError("Unexpected chapter order")
        paragraphs = re.findall(r"<p(?:\s[^>]*)?>(.*?)</p>", section, re.S)
        prose = html.unescape("".join(re.sub(r"<[^>]+>", "", paragraph) for paragraph in paragraphs))
        chapters.append("".join(prose.split()))
    if len(chapters) != 14:
        raise ValueError("Expected fourteen chapters")
    return chapters


def verify(work, archived, epub):
    if (len(archived) != work["original_bytes"] or sha(archived) != work["html_sha256"]
            or base64.b32encode(hashlib.sha1(archived).digest()).decode() != work["cdx_sha1_base32"]
            or sha(epub) != work["epub"]["epub_sha256"]):
        raise ValueError("Archive or official ebook differs from the reviewed edition")
    source = archived.decode("utf-8")
    license_panel = re.search(r'<div class="contents-work-outline-license">(.*?)</div>', source, re.S)
    if not license_panel or not all(x in license_panel[1] for x in (
            'href="http://creativecommons.org/licenses/by/4.0/deed.ja" rel="license"', '<strong>CC BY</strong>')):
        raise ValueError("Work-level CC BY 4.0 grant missing")
    if not all(x in source for x in (
            f'<h1>{work["title"]}</h1>', f'href="/a/{work["author_id"]}/" rel="author"',
            f'<span>{work["author"]}</span>', '<li class="adult"><span>成人向け</span></li>',
            '<li class="attention"><span>強い性的表現</span></li>')):
        raise ValueError("Archived author, work, or work classification differs")
    span = work["span"]
    center = checked_span(archived, span, span["digest"])
    chapters = html_chapters(source)
    if sha("\n".join(chapters).encode()) != work["canonical_chapter_prose_sha256"] or center not in chapters[0]:
        raise ValueError("Archived chapter text differs")
    edition = work["epub"]
    with zipfile.ZipFile(io.BytesIO(epub)) as book:
        chapter_one = book.read(edition["member"])
        if (sha(chapter_one) != edition["member_sha256"]
                or checked_span(chapter_one, edition, span["digest"]) != center):
            raise ValueError("Chapter-one occurrence differs in the ebook")
        for n, body in enumerate(chapters, 1):
            chapter = ElementTree.fromstring(book.read(f"OEBPS/chapter{n}.xhtml"))
            paragraphs = chapter.findall(".//{*}body//{*}p")
            prose = "".join("".join("".join(p.itertext()).split()) for p in paragraphs)
            expected = body + (work["title"] if n == 14 else "")
            if prose != expected:
                raise ValueError(f"Ebook chapter {n} differs from the archived prose")
    return chapters, center


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cross-check", action="store_true", help="Compare both current publisher sites as well")
    args = parser.parse_args()
    work = json.loads(RECEIPT.read_bytes())
    chapters, center = verify(work, download(work["capture_url"]), download(work["epub"]["url"]))
    if args.cross_check:
        if html_chapters(download(work["work_url"]).decode("utf-8")) != chapters:
            raise ValueError("Current Hoshizora chapter text differs from the archived work")
        independent = download(work["independent_chapter_url"]).decode("utf-8")
        if independent.count(f"<p>　{center}</p>") != 1:
            raise ValueError("Separate BLove edition does not reproduce the complete line exactly once")
    print(json.dumps({"chapters": len(chapters), "chapter_prose_characters": sum(map(len, chapters)),
                      "center_characters": len(center), "current_sites_checked": args.cross_check}))


if __name__ == "__main__":
    main()
