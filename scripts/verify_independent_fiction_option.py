"""Verify reviewed passages from the CC BY 4.0 Hoshizora novel against its original editions."""

import argparse
import base64
import hashlib
import html
import io
import json
import re
import zipfile
from pathlib import Path
from xml.etree import ElementTree

from hoshizora_selection import archived_publication, fetch_publication


RECEIPT = Path(__file__).resolve().parents[1] / "docs/independent-fiction-option.json"


def download(url):
    return fetch_publication(url, 2_000_000)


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


def verify_archive(work, archived):
    if (len(archived) != work["original_bytes"] or sha(archived) != work["html_sha256"]
            or base64.b32encode(hashlib.sha1(archived).digest()).decode() != work["cdx_sha1_base32"]):
        raise ValueError("Archive differs from the reviewed edition")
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
    if sha("\n".join(chapters).encode()) != work["canonical_chapter_prose_sha256"]:
        raise ValueError("Archived chapter text differs")
    chapter_num = span["chapter"]
    section = re.search(rf'<section id="chapter{chapter_num}">(.*?)</section>', source, re.S)
    if not section or not section.start(1) <= span["start"] < span["end"] <= section.end(1):
        raise ValueError("Occurrence is outside the reviewed chapter")
    return chapters, center


def verify(work, archived, epub):
    chapters, center = verify_archive(work, archived)
    edition = work["epub"]
    if sha(epub) != edition["epub_sha256"]:
        raise ValueError("Official ebook differs from the reviewed edition")
    with zipfile.ZipFile(io.BytesIO(epub)) as book:
        if edition["member"] != f'OEBPS/chapter{work["span"]["chapter"]}.xhtml':
            raise ValueError("Ebook member and reviewed chapter disagree")
        member = book.read(edition["member"])
        if (sha(member) != edition["member_sha256"]
                or checked_span(member, edition, work["span"]["digest"]) != center):
            raise ValueError("Reviewed occurrence differs in the ebook")
        for n, body in enumerate(chapters, 1):
            chapter = ElementTree.fromstring(book.read(f"OEBPS/chapter{n}.xhtml"))
            paragraphs = chapter.findall(".//{*}body//{*}p")
            prose = "".join("".join("".join(p.itertext()).split()) for p in paragraphs)
            expected = body + (work["title"] if n == 14 else "")
            if prose != expected:
                raise ValueError(f"Ebook chapter {n} differs from the archived prose")
    return chapters, center


def check_independent(work, independent, center):
    bodies = re.findall(r'<li class="fs-novel-section">(.*?)</li>', independent.decode("utf-8"), re.S)
    if len(bodies) != 1:
        raise ValueError("Missing independent chapter body")
    lines = [html.unescape(re.sub(r"<[^>]+>", "", p)) for p in re.findall(r"<p>(.*?)</p>", bodies[0], re.S)]
    if lines.count("　" + center) != 1:
        raise ValueError("Independent chapter does not contain the complete line exactly once")
    pinned = work.get("independent_chapter_body_sha256")
    if pinned and sha("\n".join(lines).encode()) != pinned:
        raise ValueError("Independent chapter prose differs from the reviewed cross-publication")


def resolve(work):
    _, center = verify_archive(work, archived_publication(work["capture_url"], 2_000_000))
    span = work["span"]
    return {"origin": "hoshizora-bunko", "work_id": work["work_id"], "source_url": work["work_url"],
            "start": span["start"], "end": span["end"], "digest": span["digest"], "surface": center,
            "attribution": work["attribution"]}


def check_publisher(work):
    chapters, center = verify(work, archived_publication(work["capture_url"], 2_000_000), download(work["epub"]["url"]))
    check_independent(work, download(work["independent_chapter_url"]), center)
    return chapters, center


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cross-check", action="store_true", help="Compare both current publisher sites as well")
    args = parser.parse_args()
    work = json.loads(RECEIPT.read_bytes())
    if args.cross_check:
        chapters, center = check_publisher(work)
        if html_chapters(download(work["work_url"]).decode("utf-8")) != chapters:
            raise ValueError("Current Hoshizora chapter text differs from the archived work")
    else:
        chapters, center = verify(work, archived_publication(work["capture_url"], 2_000_000), download(work["epub"]["url"]))
    print(json.dumps({"chapters": len(chapters), "chapter_prose_characters": sum(map(len, chapters)),
                      "center_characters": len(center), "current_sites_checked": args.cross_check}))


if __name__ == "__main__":
    main()
