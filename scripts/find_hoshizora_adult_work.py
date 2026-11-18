"""Search only Hoshizora work pages in production shards 20–174 for adult fiction."""

import argparse
import json
import html
import io
import zipfile
import xml.etree.ElementTree as ET
import re
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlsplit

import requests

import audit_literary_ratings as rating
import chapter_frame as chapters
import hoshizora_rating_check as publisher
import precision_policy


AGE = {"全年齢対象", "児童向け", "少年向け", "青年向け", "成人向け"}
PLAUSIBLE = {"plausible_work_adult_label", "unattached_adult_cue", "potential_adult_narrative"}
FETCH_ERROR = (requests.RequestException, OSError, ValueError, EOFError)


def source_portion(shard, cfg, root, bounded, historical, privacy, wait):
    file = root / "baseline" / f"{shard.number:03d}.json"
    while not file.exists():
        if not wait:
            raise ValueError("The expanded baseline is incomplete")
        time.sleep(10)
    groups = sorted(chapters.manifest.expected_frame(cfg, shard))
    checkpoint = chapters.load_json(file)
    label = {"plan": rating.PLAN, "shard": shard.number, "groups_sha256": chapters.digest(groups)}
    base = checkpoint["data"]
    if label != checkpoint["identity"] or chapters.digest([label, base]) != checkpoint["sha256"]:
        raise ValueError("URL checkpoint differs from pinned frame")
    counts = Counter(source_pages=base["documents"], source_groups=base["groups_scanned"])
    expected = base["raw_documents"].get("hoshizora-work", 0)
    eligible = []
    if expected:
        reserved, _ = rating.audit.frame_group(shard, cfg, final=True)
        with chapters.source.open_shard(shard, read_ahead=0) as reader:
            excluded = rating.shard_review_exclusions(cfg, shard, groups, reader, bounded, historical)
            for n in base["hit_groups"]:
                targets = {}
                for row, record in reader.rows(n, columns=("url",)):
                    url = record["url"]
                    if not isinstance(url, str) or "slib.net/" not in url.lower():
                        continue
                    if chapters.production_chapter_kind(url) != "hoshizora-work":
                        continue
                    counts["numeric_work_urls"] += 1
                    if n == reserved or row in excluded:
                        counts["qa_omitted_pages"] += 1
                        continue
                    targets[row] = url
                if not targets:
                    continue
                seen = 0
                for row, record in reader.rows(n, columns=("text", "file_path", "dump", "date")):
                    if row not in targets:
                        continue
                    seen += 1
                    if not rating.privacy_clear(record, cfg, privacy):
                        counts["privacy_omitted_pages"] += 1
                        continue
                    counts["eligible_pages"] += 1
                    eligible.append((targets[row], row, record))
                if seen != len(targets):
                    raise ValueError("Missing original work page")
        if counts["numeric_work_urls"] != expected:
            raise ValueError("Hoshizora URL count differs from the baseline")
    return counts, eligible, checkpoint["sha256"]


def fetch_live(url):
    try:
        return publisher.live(url)
    except FETCH_ERROR:
        return None


def colophon_edition(packed):
    """Adapt the publisher EPUB's colophon and chapter paragraphs to the shared body matcher."""
    with zipfile.ZipFile(io.BytesIO(packed)) as book:
        relevant = [
            item
            for item in book.infolist()
            if re.fullmatch(
                r"OEBPS/(?:content\.opf|colophon\.xhtml|chapter[0-9]+\.xhtml)", item.filename
            )
        ]
        if len(relevant) > 3000 or sum(x.file_size for x in relevant) > 5_000_000:
            raise ValueError("Publisher EPUB exceeds the bounded edition check")
        if book.getinfo("mimetype").file_size != 20 or book.read("mimetype") != b"application/epub+zip":
            raise ValueError("Expected an EPUB work edition")
        colophon = ET.fromstring(book.read("OEBPS/colophon.xhtml"))
        package = ET.fromstring(book.read("OEBPS/content.opf"))
        title = package.findtext(".//{http://purl.org/dc/elements/1.1/}title") or ""
        fields = {}
        for tr in colophon.findall(".//{*}tr"):
            key, value = tr.find("{*}th"), tr.find("{*}td")
            if key is not None and value is not None:
                fields["".join(key.itertext()).strip()] = "".join(value.itertext()).strip()
        tags = [fields.get(key, "") for key in ("形式", "文章量", "レーティング")]
        if tags[-1] not in AGE or not title:
            raise ValueError("Unrecognized colophon age rating or missing title")
        authors = set()
        for profile in colophon.findall('.//{*}section[@class="author"]'):
            if (profile.findtext("{*}h2") or "").strip() != fields.get("作"):
                continue
            for link in profile.findall(".//{*}a"):
                match = re.fullmatch(r"https?://slib\.net/a/(\d+)/?", link.get("href", ""))
                if match:
                    authors.add(match[1])
        parts = [
            "<h1>" + html.escape(title) + "</h1>",
            '<div class="workinfo-outline"><ul>'
            + "".join("<li>" + html.escape(t) + "</li>" for t in tags)
            + "</ul></div>",
            *[f'<a href="/a/{a}/" rel="author"></a>' for a in sorted(authors)],
        ]
        for item in relevant:
            if not re.fullmatch(r"OEBPS/chapter[0-9]+\.xhtml", item.filename):
                continue
            body = ET.fromstring(book.read(item)).find("{*}body")
            if body is not None:
                parts.extend(
                    [
                        "<section data-text>",
                        *[
                            "<p>" + html.escape("".join(p.itertext())) + "</p>"
                            for p in body.findall(".//{*}p")
                        ],
                        "</section>",
                    ]
                )
        return "".join(parts).encode()


def fetch_epub(url):
    parsed = urlsplit(url)
    if parsed.hostname != "slib.net" or not re.fullmatch(r"/[0-9]+/?", parsed.path):
        return None
    edition = "https://slib.net" + parsed.path.rstrip("/") + ".epub"
    try:
        with requests.get(edition, stream=True, allow_redirects=False, timeout=(4, 12)) as response:
            if response.status_code != 200:
                return None
            return colophon_edition(publisher.read_limited(response, 2_000_000))
    except (*FETCH_ERROR, ET.ParseError, KeyError, zipfile.BadZipFile):
        return None


def verify_work(records, previous_author, epub_lookup=None):
    url = records[0][0]
    flags = {"works_checked"}
    live = fetch_live(url)
    live_tags = set()
    matches = []
    if live:
        flags.add("current_page_available")
        live_tags = set(publisher.outline_tags(live.decode("utf-8-sig", errors="replace")))

    def assess(raw, when):
        if raw:
            for reference, row, record in records:
                try:
                    result = publisher.match_work(raw, record["text"])
                except UnicodeError:
                    continue
                if "body_matched" in result:
                    for age in sorted(AGE):
                        if "rating_" + age in result:
                            matches.append((when, age, row, record, raw, result))
                            break
            return any(m[0] == when for m in matches)
        return False

    assess(live, "current")
    if matches:
        flags.add("current_rating_body_matched")
    elif epub_lookup:
        flags.add("current_epub_attempted")
        epub = epub_lookup(url)
        if epub:
            flags.add("current_epub_colophon_read")
            live_tags.update(publisher.outline_tags(epub.decode()))
            if assess(epub, "current_epub"):
                flags.add("current_epub_rating_body_matched")
    local = set.union(*(rating.signals(r["text"], "hoshizora-work") for _, _, r in records))
    possible = bool("成人向け" in live_tags or local & PLAUSIBLE)
    if possible:
        flags.add("plausible_work_referred")
        for ref, _, record in records:
            try:
                if assess(publisher.historical(record, ref), "same_capture"):
                    break
            except FETCH_ERROR:
                pass
            try:
                near = publisher.nearby_capture(record, ref)
                if near and assess(near[1], "dated_nearby"):
                    break
            except FETCH_ERROR:
                pass
    if not matches:
        flags.add("unresolved_rating")
        if "成人向け" in live_tags:
            flags.add("unverified_adult_label")
        return flags, None
    order = {"same_capture": 0, "dated_nearby": 1, "current": 2, "current_epub": 3}
    matches.sort(key=lambda m: order[m[0]])
    when, age, row, record, raw, result = matches[0]
    flags.update({"best_" + when, "best_rating_" + age})
    if len({v[1] for v in matches}) > 1:
        flags.add("inconsistent_edition_ratings")
    if age != "成人向け" or "inconsistent_edition_ratings" in flags:
        return flags, None
    if "tag_小説" not in result:
        flags.add("adult_rating_other_or_undetermined_form")
        return flags, None
    # Capture only publisher-identified author account IDs. Names and IDs stay in memory.
    head = raw.decode("utf-8-sig", errors="replace")
    authors = set(
        re.findall(
            r'<a\b(?=[^>]*\brel=["\']author["\'])(?=[^>]*\bhref=["\']/a/([0-9]+)/?["\'])[^>]*>',
            head,
            re.I,
        )
    )
    independent = len(authors) == 1 and previous_author not in authors
    flags.add("adult_rated_body_matched_fiction")
    flags.add(
        "distinct_author_account_from_external_control"
        if independent
        else "independent_author_unconfirmed"
    )
    return flags, (row, record, when, independent)


def study(state, wait, review):
    cfg = chapters.load_json(state / "candidate-05-precision/candidates/policy.json")
    root = state / "literary-frame/expanded-v2/cache" / rating.PLAN
    if (
        chapters.digest(cfg) != chapters.Q5
        or chapters.digest(chapters.load_json(root / "plan.json")) != rating.PLAN
    ):
        raise ValueError("Expected the pinned expanded production frame")
    bounded = rating.audit.bounded_tuning_rows()
    history = (
        bounded
        | rating.audit.register_prior_exclusions()
        | rating.audit.reviewed_substitute_rows()
        | rating.earlier_reviewed_rows()
    )
    privacy = precision_policy.PrecisionPolicy(None)
    author = chapters.load_json(Path(__file__).resolve().parents[1] / "docs/external-selection-v3.json")[
        "hoshizora"
    ]["author_id"]
    counts = Counter()
    works = defaultdict(list)
    stamps = []
    catalog = chapters.source.shards()[20:175]

    def read(shard):
        return source_portion(shard, cfg, root, bounded, history, privacy, wait)

    with ThreadPoolExecutor(max_workers=3) as pool:
        for i, (part, eligible, stamp) in enumerate(pool.map(read, catalog), 1):
            counts.update(part)
            for url, row, record in eligible:
                works[urlsplit(url).path.strip("/")].append((url, row, record))
            stamps.append(stamp)
            if i % 25 == 0 or i == len(catalog):
                print(
                    json.dumps(
                        {"shards_complete": i, "scope_shards": len(catalog), "aggregate": dict(counts)}
                    ),
                    flush=True,
                )
    candidates = []
    with ThreadPoolExecutor(max_workers=2) as pool:
        for flags, candidate in pool.map(
            lambda records: verify_work(records, str(author), fetch_epub), works.values()
        ):
            counts.update(flags)
            if candidate:
                candidates.append(candidate)
    report = {
        "source": chapters.source.REVISION,
        "expanded_url_plan": rating.PLAN,
        "shards_inclusive": [20, 174],
        "checkpoints_sha256": chapters.digest(stamps),
        "counts": dict(counts),
    }
    print(json.dumps(report, ensure_ascii=False, sort_keys=True), flush=True)
    if review and candidates:
        # No full texts or coordinates are written to disk. A repeatable rank addresses an eligible work.
        for n, (row, record, when, independent) in enumerate(candidates, 1):
            print(
                json.dumps(
                    {
                        "rank": n,
                        "work_rating_source": when,
                        "independent_author": independent,
                        "source_characters": len(record["text"]),
                    }
                ),
                flush=True,
            )
        while True:
            try:
                command = input("Review rank or finish: ").strip()
            except EOFError:
                break
            if command == "finish":
                break
            approval = re.fullmatch(r"approved ([0-9]+) ([0-9]+) ([0-9]+)", command)
            if approval and 1 <= int(approval[1]) <= len(candidates):
                row, record, _, _ = candidates[int(approval[1]) - 1]
                start, end = int(approval[2]), int(approval[3])
                if 0 <= start < end <= len(record["text"]):
                    entry = chapters.manifest.Entry.from_text(row, start, end, record["text"])
                    print(
                        json.dumps(
                            {"row": row, "start": start, "end": end, "digest": entry.digest.hex()}
                        ),
                        flush=True,
                    )
            if command.isdecimal() and 1 <= int(command) <= len(candidates):
                _, record, _, _ = candidates[int(command) - 1]
                print(record["text"], flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("state", type=Path)
    parser.add_argument("--wait-for-baseline", action="store_true")
    parser.add_argument(
        "--review",
        action="store_true",
        help="Inspect only privacy-cleared, body-matched, adult-rated fiction in memory",
    )
    args = parser.parse_args()
    study(args.state, args.wait_for_baseline, args.review)
