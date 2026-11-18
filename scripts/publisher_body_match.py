"""Check fixed polished source occurrences against a live publisher's identified story body."""

import time
import hashlib
import re
from collections import Counter
from datetime import datetime, timezone
from urllib.parse import parse_qsl, urljoin, urlsplit

import requests

import audit_literary_ratings as ratings
import chapter_frame as chapter
import fineweb_pilot
import hoshizora_rating_check
import precision_policy
import source_snapshot as source


MAX_HTML = 2 << 20


def episode_key(url):
    try:
        parsed = urlsplit(url)
        if parsed.scheme not in ("http", "https") or parsed.username or parsed.password or parsed.port:
            return None
    except ValueError:
        return None
    # An Everystar query can select a specific page of a work.
    return ((parsed.hostname or "").removeprefix("www."), parsed.path.rstrip("/"), parsed.query)


def strict_reader_route(kind, url):
    identity = episode_key(url)
    if identity is None:
        return False
    host, path, query = identity
    if kind == "estar":
        return bool(host == "estar.jp" and re.fullmatch(r"/novels/[0-9]+/viewer", path)
                    and (not query or re.fullmatch(r"page=[1-9][0-9]*", query)))
    if kind == "alphapolis":
        return bool(host == "alphapolis.co.jp" and not query and
                    re.fullmatch(r"/novel/[0-9]+/[0-9]+/episode/[0-9]+", path))
    return False


def publisher_html(session, url, kind):
    original = episode_key(url)
    if original is None or chapter.production_chapter_kind(url) != kind:
        return "not_the_same_episode", None
    if original[2]:
        query = parse_qsl(original[2], keep_blank_values=True)
        if not (kind == "estar" and len(query) == 1 and query[0][0] == "page" and query[0][1].isdecimal()):
            return "unverified_query", None
    if url.startswith("http://"):
        url = "https://" + url[len("http://"):]
    for _ in range(4):
        try:
            with session.get(url, stream=True, allow_redirects=False, timeout=(6, 12)) as response:
                if response.is_redirect:
                    url = urljoin(url, response.headers["Location"])
                    if episode_key(url) != original or chapter.production_chapter_kind(url) != kind:
                        return "redirected_away_from_episode", None
                    continue
                if response.status_code != 200:
                    return f"http_{response.status_code}", None
                if "html" not in response.headers.get("Content-Type", "").lower():
                    return "non_html", None
                chunks = bytearray()
                for chunk in response.iter_content(65536):
                    chunks.extend(chunk)
                    if len(chunks) > MAX_HTML:
                        return "over_download_limit", None
                try:
                    # These four contemporary readers serve UTF-8. Unknown encodings
                    # are counted separately instead of masking a failed match.
                    return "available", chunks.decode("utf-8-sig")
                except UnicodeDecodeError:
                    return "other_encoding", None
        except (requests.RequestException, ValueError):
            return "request_failed", None
    return "redirect_limit", None


def original_record(session, row):
    params = {"dataset": source.DATASET, "config": "jpn_Jpan", "split": "train", "offset": row, "length": 1}
    try:
        with session.get(fineweb_pilot.API + "/rows", params=params, timeout=(4, 8)) as response:
            if response.status_code == 200 and response.headers.get("X-Revision") == source.REVISION:
                page = response.json()
                item, = page["rows"]
                if (not page.get("partial") and page["num_rows_total"] == source.POPULATION
                        and item["row_idx"] == row and item.get("truncated_cells") == []):
                    return item["row"], "verified_viewer"
    except (requests.RequestException, KeyError, ValueError):
        pass
    records = list(source.selected_rows([row], ("text", "url", "date", "dump", "file_path")))
    if len(records) != 1 or records[0][0] != row:
        raise ValueError("Could not recover the pinned source row")
    return records[0][1], "verified_parquet"


def check_panel(panel, *, on_public=None):
    from publisher_body_html import classify_with_regions

    checked_date = datetime.now(timezone.utc).date().isoformat()
    summary = {}
    draw = []
    observed = []
    overlay = precision_policy.PrecisionPolicy(None)
    # Reapply the established whole-source literary privacy checks before contact.
    settings = {"final_checks": True}
    with requests.Session() as session:
        session.headers["Accept-Language"] = "ja"
        for kind, members in sorted(panel.items()):
            tally = Counter()
            for _, row, entries in members:
                tally["sampled_documents"] += 1
                tally["sampled_occurrences"] += len(entries)
                draw.append([kind, [entry.sentence_id for entry in entries]])
                try:
                    record, transport = original_record(session, row)
                except requests.RequestException:
                    tally["source_unavailable_documents"] += 1
                    continue
                if chapter.production_chapter_kind(record["url"]) != kind:
                    raise ValueError("Source row is no longer the expected literary type")
                try:
                    surfaces = [entry.recover(record["text"]) for entry in entries]
                except ValueError:
                    raise ValueError("Pinned source offsets or surface digest changed") from None
                tally[transport] += 1
                if not ratings.privacy_clear(record, settings, overlay):
                    tally["whole_source_held_documents"] += 1
                    continue
                tally["public_documents"] += 1
                tally["public_occurrences"] += len(surfaces)
                cues = ratings.signals(record["text"], kind)
                for cue in sorted(cues):
                    tally["source_cue/" + cue] += 1
                status, html = publisher_html(session, record["url"], kind)
                tally["publisher_fetch/" + status] += 1
                observed.append([kind, status, hashlib.sha256(html.encode()).hexdigest() if html else None])
                if html is not None:
                    marker, match, regions = classify_with_regions(kind, html, surfaces)
                    tally["current_structure/" + marker] += 1
                    for state, region in zip(match, regions, strict=True):
                        tally["current_occurrences/" + state] += 1
                        if state == "outside_body":
                            tally["outside_region/" + region] += 1
                    if "body" in match:
                        tally["documents_with_body_match"] += 1
                        if {"potential_adult_narrative", "plausible_work_adult_label"} & cues:
                            tally["body_matched_documents_with_possible_work_or_narrative_cue"] += 1
                captured_html = None
                if status not in {"not_the_same_episode", "unverified_query"} and tally["historical_attempted_documents"] < 2:
                    tally["historical_attempted_documents"] += 1
                    try:
                        if hasattr(record["date"], "isoformat"):
                            record = {**record, "date": record["date"].isoformat()}
                        capture = hoshizora_rating_check.historical(record, record["url"])
                        captured_html = capture.decode("utf-8-sig") if capture else None
                    except (KeyError, ValueError, TypeError, AttributeError, OSError, EOFError, requests.RequestException):
                        captured_html = None
                    if captured_html is not None:
                        tally["exact_historical_documents"] += 1
                        marker, found, _ = classify_with_regions(kind, captured_html, surfaces)
                        tally["historical_structure/" + marker] += 1
                        tally.update("historical_occurrences/" + label for label in found)
                        tally["historical_documents_with_body_match"] += "body" in found
                if on_public:
                    on_public(kind, entries, surfaces, status, html, captured_html, record["url"])
                time.sleep(0.5)
            summary[kind] = dict(tally)
    return {"publisher_check_utc_date": checked_date, "by_publisher": summary,
            "ordered_polished_sample_sha256": chapter.digest(draw),
            "ordered_public_fetches_sha256": chapter.digest(observed)}
