"""Inspect aggressive sentence eligibility rules on the pinned Japanese web pilot."""

import argparse
import json
import random
import re
import unicodedata
from collections import Counter
from functools import lru_cache

import fineweb_pilot as pilot
import kanji_pair_pilot as pairs
from locality_templates import locality_template_reason, repeated_locality_keys


SHORT_LIMIT = 24
CLOSERS = "」』】〉》〕〗〙〛）］｝)]}”’»›\"'"
END_MARKS = "。｡．.!！?？"
ELLIPSIS_END = re.compile(
    r"(?:[…‥]|[.．]{3,}|。{3,})[" + re.escape(CLOSERS + END_MARKS) + r"\s]*\Z"
)
SPACES = re.compile(r"\s+")
COMMENT_LABEL = re.compile(
    r"[-•・●■□▶▷*#\s]*(?:人気の?|新着の?|最新の?|すべての|全ての)?"
    r"コメント(?:一覧|欄|を表示)?\s*(?:\(\s*[0-9,]+\s*件?\s*\)|[0-9,]+\s*件)?"
)


@lru_cache(maxsize=8192)
def is_japanese_letter(char):
    if pilot.is_kanji(char) or char == "〇":
        return True
    return unicodedata.name(char, "").startswith(
        ("HIRAGANA LETTER ", "KATAKANA LETTER ", "HALFWIDTH KATAKANA LETTER ")
    )


def _end_before_closers(text):
    tail = text.rstrip()
    while tail and tail[-1] in CLOSERS:
        tail = tail[:-1].rstrip()
    return tail


def has_sentence_end(text):
    return _end_before_closers(text).endswith(tuple(END_MARKS))


def strict_reasons(text, *, short_limit=SHORT_LIMIT):
    """Return every matching fragment-level reason, without changing source text."""
    text = text.strip()
    reasons = []
    if not any(map(is_japanese_letter, text)):
        reasons.append("no_japanese")
    if ELLIPSIS_END.search(text):
        reasons.append("terminal_ellipsis")
    tail = _end_before_closers(text)
    if tail.endswith(("、", "，", ",")):
        reasons.append("trailing_comma")
    gaps = SPACES.findall(text)
    if len(gaps) >= 4 or any(len(gap) >= 3 for gap in gaps):
        reasons.append("space_heavy")
    if not tail.endswith(tuple(END_MARKS)) and len(text) - sum(map(len, gaps)) <= short_limit:
        reasons.append("short_without_stop")
    # Width folding is confined to layout matching, so offsets refer to the source.
    layout = unicodedata.normalize("NFKC", text)
    if COMMENT_LABEL.fullmatch(layout):
        reasons.append("comment_label")
    if layout.startswith("|") and layout.endswith("|") and layout.count("|") >= 3:
        reasons.append("pipe_table")
    return tuple(reasons)


def locality_catalog(records):
    observations = (
        (fragment, row["url"])
        for _, row in records
        for fragment, line, marks in pilot.flagged_candidates(row["text"])
        if pairs.passes_targeted_filter(fragment, line, marks)
    )
    return repeated_locality_keys(observations)


def selection_reasons(text, url, *, short_limit=SHORT_LIMIT, repeated=frozenset()):
    reasons = strict_reasons(text, short_limit=short_limit)
    locality = locality_template_reason(text, url, repeated=repeated)
    return reasons + (locality,) if locality else reasons


def profile(records, short_limit, *, repeated=frozenset()):
    before, kept = 0, 0
    documents_before, documents_kept = 0, 0
    hits = Counter()
    exclusive = Counter()
    for _, row in records:
        doc_before, doc_kept = 0, 0
        for fragment, line, marks in pilot.flagged_candidates(row["text"]):
            if not pairs.passes_targeted_filter(fragment, line, marks):
                continue
            doc_before += 1
            reasons = selection_reasons(fragment, row["url"], short_limit=short_limit, repeated=repeated)
            hits.update(reasons)
            if len(reasons) == 1:
                exclusive.update(reasons)
            if not reasons:
                doc_kept += 1
        before += doc_before
        kept += doc_kept
        documents_before += bool(doc_before)
        documents_kept += bool(doc_kept)
    return {"revision": pilot.REVISION, "sample_seed": pilot.SEED, "short_limit": short_limit,
            "previously_eligible": before, "eligible": kept, "documents_before": documents_before,
            "documents_kept": documents_kept, "rule_hits": hits, "exclusive_hits": exclusive}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--short-limit", type=int, default=SHORT_LIMIT,
                        help="Maximum nonspace length filtered for missing terminal punctuation")
    args = parser.parse_args()
    if args.short_limit < 0:
        parser.error("--short-limit must be nonnegative")
    offsets = random.Random(pilot.SEED).sample(range(pilot.POPULATION), pilot.SAMPLE_SIZE)
    repeated = locality_catalog(pilot.viewer_rows(offsets))
    print(json.dumps(profile(pilot.viewer_rows(offsets), args.short_limit, repeated=repeated), indent=2))


if __name__ == "__main__":
    main()
