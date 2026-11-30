"""Profile a fixed random sample of FineWeb2 Japanese train documents in memory."""

import argparse
import concurrent.futures
import json
import math
import random
import re
import statistics
import subprocess
import time
import unicodedata
import urllib.error
import urllib.request
from collections import Counter
from email.utils import parsedate_to_datetime
from functools import lru_cache
from urllib.parse import urlsplit


REVISION = "af9c13333eb981300149d5ca60a8e9d659b276b9"
POPULATION = 400_138_563
SAMPLE_SIZE = 384
SEED = 20261118
API = "https://datasets-server.huggingface.co"
CONFIG = "dataset=HuggingFaceFW%2Ffineweb-2&config=jpn_Jpan"
BOUNDARY = re.compile(r"[。！？!?]+[」』）)】”’]*|\r\n|[\n\r]")
STOP_AT_END = re.compile(r"[。！？!?][」』）)】”’]*$")
YAHOO_STOP = re.compile(r"(?<![A-Za-zＡ-Ｚａ-ｚ0-9０-９])[YＹ][aａ][hｈ][oｏ][oｏ][!！]", re.I)
MUSUME_STOP = re.compile(r"(?:モー娘|モーニング娘)。")
DIGIT = re.compile(r"[0-9０-９]")
LATIN = re.compile(r"[A-Za-zＡ-Ｚａ-ｚ]")
URL_LINE = re.compile(r"https?://[^\s]+", re.I)
UI_LABELS = frozenset(
    "プライバシーポリシー サイトマップ お問い合わせ ログイン 会員登録 "
    "記事をシェア 次の記事 前の記事 カートに入れる".split()
)


def fetch(endpoint):
    for attempt in range(6):
        try:
            with urllib.request.urlopen(f"{API}/{endpoint}", timeout=45) as response:
                if response.headers.get("X-Revision") != REVISION:
                    raise ValueError("Dataset Viewer revision differs from the pinned revision")
                payload = json.load(response)
                if payload.get("partial"):
                    raise ValueError("Dataset Viewer returned partial data")
                return payload
        except urllib.error.HTTPError as error:
            if error.code not in {408, 429, 500, 502, 503, 504} or attempt == 5:
                raise
            retry_after = error.headers.get("Retry-After")
            if retry_after and retry_after.isdigit():
                delay = int(retry_after)
            elif retry_after:
                delay = max(0, parsedate_to_datetime(retry_after).timestamp() - time.time())
            else:
                delay = 60 if error.code == 429 else 2 ** attempt
            time.sleep(delay)
        except (urllib.error.URLError, TimeoutError):
            if attempt == 5:
                raise
            time.sleep(2 ** attempt)


def protected_stops(text):
    for match in YAHOO_STOP.finditer(text):
        yield match.end() - 1
    for match in MUSUME_STOP.finditer(text):
        stop = match.end() - 1
        if stop + 1 == len(text) or text[stop + 1].isspace():
            continue
        from yomi_segmentation import selection_sudachi_b

        start = max(0, match.start() - 48)
        probe = text[start:stop] + text[stop + 1:stop + 49]
        if any(token.begin() == stop - start and token.part_of_speech()[0] == "助詞"
               for token in selection_sudachi_b(probe)):
            yield stop


def candidates(text):
    start = 0
    protected = set(protected_stops(text))
    for match in BOUNDARY.finditer(text):
        if match.start() in protected and match[0][1:2] not in ("。", "！", "？", "!", "?"):
            continue
        end = match.start() if match[0][0] in "\r\n" else match.end()
        fragment = text[start:end].strip()
        if fragment:
            yield fragment
        start = match.end()
    tail = text[start:].strip()
    if tail:
        yield tail


@lru_cache(maxsize=8192)
def is_kanji(character):
    return unicodedata.name(character, "").startswith(
        ("CJK UNIFIED IDEOGRAPH-", "CJK COMPATIBILITY IDEOGRAPH-")
    )


def fetch_document(offset):
    payload = fetch(f"rows?{CONFIG}&split=train&offset={offset}&length=1")
    row, = payload["rows"]
    if (row["row_idx"] != offset or row.get("truncated_cells") != []
            or payload["num_rows_total"] != POPULATION):
        raise ValueError(f"Incomplete or mismatched row at offset {offset}")
    return row["row"]


def flagged_candidates(text):
    """Yield each fragment with its source line and narrow cleaning signals."""
    seen = set()
    for line in re.split(r"\r\n|[\r\n]", text):
        line = line.strip()
        if not line:
            continue
        repeat = len(line) >= 8 and line in seen
        seen.add(line)
        for fragment in candidates(line):
            marks = []
            if repeat:
                marks.append("repeat_line")
            if fragment.rstrip("。！？!?") in UI_LABELS:
                marks.append("ui_label")
            if URL_LINE.fullmatch(line):
                marks.append("url_line")
            yield fragment, line, marks


def summarize_document(original):
    lengths = Counter()
    kept_lengths = Counter()
    raw = Counter()
    kept = Counter()
    flags = Counter()
    raw_text = original["text"]
    for limit in (100, 250):
        if raw_text.count("。") < len(raw_text) / limit:
            flags[f"sparse_{limit}"] = 1
    for fragment, _, marks in flagged_candidates(raw_text):
        counts = {
            "fragments": 1, "characters": len(fragment),
            "kanji": sum(map(is_kanji, fragment)),
            "digits": int(bool(DIGIT.search(fragment))),
            "latin": int(bool(LATIN.search(fragment))),
            "no_end_mark": int(not STOP_AT_END.search(fragment)),
        }
        raw.update(counts)
        lengths[len(fragment)] += 1
        if marks:
            flags.update(marks)
            flags["any"] += 1
        else:
            kept.update(counts)
            kept_lengths[len(fragment)] += 1
    # Only numeric summaries and a hostname for a distinct-count diagnostic leave this function.
    return raw, kept, flags, lengths, kept_lengths, urlsplit(original["url"]).hostname


def distribution(documents, count_slot, lengths_slot):
    counts = [doc[count_slot] for doc in documents]
    total = sum((row["fragments"] for row in counts))
    lengths = Counter()
    for doc in documents:
        lengths.update(doc[lengths_slot])
    if total == 0:
        return {"fragments": 0}
    result = {"fragments": total}
    for name in ("characters", "kanji", "digits", "latin", "no_end_mark"):
        mean = sum(row[name] for row in counts) / total
        residuals = [row[name] - mean * row["fragments"] for row in counts]
        # Linearized standard error of a ratio of totals, sampling whole documents.
        se = math.sqrt(len(counts)) * statistics.stdev(residuals) / total
        result[name] = {"mean": mean, "approx_95_half_width": 1.96 * se}
    for probability in (0.5, 0.9):
        rank = math.ceil(probability * total)
        cumulative = 0
        for length, frequency in sorted(lengths.items()):
            cumulative += frequency
            if cumulative >= rank:
                result[f"p{int(probability * 100)}_length"] = length
                break
    return result


def aggregate(docs):
    reasons = {}
    for name in ("any", "repeat_line", "ui_label", "url_line"):
        reasons[name] = {"fragments": sum(doc[2][name] for doc in docs),
                         "documents": sum(bool(doc[2][name]) for doc in docs)}
    for limit in (100, 250):
        marked = [doc for doc in docs if doc[2][f"sparse_{limit}"]]
        reasons[f"sparse_{limit}"] = {"documents": len(marked),
                                      "fragments": sum(doc[0]["fragments"] for doc in marked)}
    return {
        "revision": REVISION, "population": POPULATION, "seed": SEED, "documents": len(docs),
        "hostnames": len({doc[5] for doc in docs if doc[5]}),
        "empty_docs": sum(not doc[0]["fragments"] for doc in docs),
        "max_fragments_in_one_doc": max(doc[0]["fragments"] for doc in docs),
        "original": distribution(docs, 0, 3), "excluding_flagged": distribution(docs, 1, 4),
        "signals": reasons,
    }


def profile_records(records, offsets, genre_helper=None):
    requested = set(offsets)
    genre_offsets = set(offsets[:48])
    docs = {}
    genres = Counter()
    subjects = Counter()
    states = Counter()
    process = None
    if genre_helper:
        process = subprocess.Popen([genre_helper], text=True, encoding="utf-8",
                                   stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    try:
        for offset, row in records:
            if offset not in requested or offset in docs:
                raise ValueError("Unexpected or repeated row")
            docs[offset] = summarize_document(row)
            if process and offset in genre_offsets:
                process.stdin.write(json.dumps({"text": row["text"]}, ensure_ascii=False) + "\n")
                process.stdin.flush()
                label = json.loads(process.stdout.readline())
                states[label["state"]] += 1
                genres[label["genre"]] += 1
                subjects[label["adult"]] += 1
    finally:
        if process:
            process.stdin.close()
            process.stdout.close()
            process.wait()
    if docs.keys() != requested:
        raise ValueError("Incomplete sample")
    report = aggregate([docs[offset] for offset in offsets])
    if genre_helper:
        report["genre_pilot"] = {"documents": len(genre_offsets), "genres": genres,
                                 "adult_subject": subjects, "status": states}
    return report


def viewer_rows(offsets):
    # Bound both concurrency and the number of resident documents.
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        for start in range(0, len(offsets), 4):
            group = offsets[start:start + 4]
            yield from zip(group, pool.map(fetch_document, group))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--genre-helper", help="Path to the compiled on-device genre classifier")
    options = parser.parse_args()
    splits = fetch(f"size?{CONFIG}")["size"]["splits"]
    train, = [split for split in splits if split["split"] == "train"]
    if train["num_rows"] != POPULATION:
        raise ValueError("Sampling frame changed")
    offsets = random.Random(SEED).sample(range(POPULATION), SAMPLE_SIZE)
    report = profile_records(viewer_rows(offsets), offsets, options.genre_helper)
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
