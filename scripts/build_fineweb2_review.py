"""Build a self-contained, private review page for the FineWeb2 reading drafts."""
import argparse
from collections import Counter, defaultdict
from functools import lru_cache
import gzip
import hashlib
import json
import re
from pathlib import Path

from bccwj_benchmark_alignment import KANJI, KANA
from bccwj_ruby import alignments, katakana, latin, pieces, width_key
from selection_manifest import _publish
from source_snapshot import REVISION


def read_records(path):
    with gzip.open(path, "rt", encoding="utf-8") as stream:
        for line in stream:
            yield json.loads(line)


def attested_readings(path):
    seen = defaultdict(Counter)
    if path:
        for record in read_records(path):
            for span in record["ruby_spans"]:
                left, right = span["span"]
                seen[width_key(record["text"][left:right])][span["reading"]] += 1
    return seen


def candidate_lookup(lexicon):
    @lru_cache(maxsize=32768)
    def lookup(surface):
        keys = {surface, width_key(surface)}
        return tuple(sorted({reading for key in keys for item in lexicon.lookup(key)
                             if KANA.fullmatch(reading := katakana(item.reading_form()))}))
    return lookup


def project_candidates(form, active, left, right, lookup):
    scope = active["span"][0]
    alternatives = set(lookup(form))
    alternatives.update(active.get("candidates", ()))
    alternatives.update(active.get("accepted_reading_alternatives", ()))
    if active.get("reading"):
        alternatives.add(active["reading"])
    for reading in sorted(alternatives):
        for alignment in alignments(form, reading):
            for a, b, value in alignment:
                if (a, b) == (left-scope, right-scope):
                    yield value


def unresolved_bases(surface, left, right):
    groups = pieces(surface)
    if groups is not None:
        return [(left+a,left+b) for kind,a,b,_ in groups if kind != "anchor"]
    if KANJI.search(surface) or any(map(latin,surface)):
        return [(left,right)]
    return []


def review_record(record, lookup, attested):
    text = record["text"]
    reviews = record["reading_review"]
    spans = {(a,b): katakana(r["reading"]) for r in record["ruby_spans"] for a,b in [r["span"]]}
    units = []
    for active in record["active_readings"]:
        start,stop = active["span"]
        form = text[start:stop]
        flags = [r for r in reviews if r["span"][0] < stop and start < r["span"][1]]
        owned = [(left,right) for left,right in spans if start <= left < right <= stop]
        if active.get("status") or active.get("method") == "kaomoji":
            continue
        if not owned and flags:
            owned = unresolved_bases(form,start,stop)
        for left,right in owned:
            surface = text[left:right]
            current = spans.get((left,right))
            # Ordered sets keep contextual candidates ahead of bare dictionary entries.
            offered = defaultdict(set)
            for reading in project_candidates(form,active,left,right,lookup):
                offered[reading].add("context")
            for reading in lookup(surface):
                offered[reading].add("dictionary")
            for reading,_ in attested.get(width_key(surface),Counter()).most_common(8):
                if KANA.fullmatch(reading):
                    offered[reading].add("bccwj")
            reasons = sorted({why for review in flags for why in review["reasons"]})
            if left == start and right == stop:
                for review in flags:
                    for option in review.get("candidates", ()):
                        normalized = katakana(option)
                        if KANA.fullmatch(normalized):
                            offered[normalized].add("context")
            if current:
                offered.pop(current,None)
            priority = {"context":0,"dictionary":1,"bccwj":2}
            candidates = sorted(offered, key=lambda key:(min(priority[v] for v in offered[key]),key))[:20]
            units.append({"span":[left,right],"reading":current,"reasons":reasons,
                          "candidates":[[key,sorted(offered[key])] for key in candidates]})
    last = 0
    for item in units:
        start,stop = item["span"]
        if not last <= start < stop <= len(text):
            raise ValueError("Overlapping or invalid reading correction units")
        last = stop
    return {key:record[key] for key in ("fineweb2_row","start","end","text","previous","next","host","genre_hint")} | {
        "units": units, "flagged": bool(reviews),
    }


def main():
    from sudachipy import dictionary
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--bccwj", type=Path, help="Optional local benchmark ruby export for additional proposals")
    parser.add_argument("--issue-repository", default="", help="Default GitHub issue destination as owner/repository")
    parser.add_argument("--previous-input-sha256", default="", help="Migrate compatible local edits from a prior draft")
    args = parser.parse_args()
    if args.previous_input_sha256 and not re.fullmatch(r"[0-9a-f]{64}",args.previous_input_sha256):
        parser.error("The previous draft identifier must be a SHA-256 digest")
    if args.issue_repository and (not re.fullmatch(r"[A-Za-z0-9-]+/[A-Za-z0-9_.-]+", args.issue_repository)
                                  or args.issue_repository.endswith(("/.", "/.."))):
        parser.error("The issue repository must look like owner/repository")
    sha = hashlib.sha256(args.input.read_bytes()).hexdigest()
    attested = attested_readings(args.bccwj)
    lookup = candidate_lookup(dictionary.Dictionary(dict="core"))
    rows = [review_record(r,lookup,attested) for r in read_records(args.input)]
    if len(rows) != 2000 or len({r["fineweb2_row"] for r in rows}) != len(rows):
        raise ValueError("Expected 2,000 distinct FineWeb2 rows")
    data = {"version":1,"revision":REVISION,"input_sha256":sha,
            "issue_repository":args.issue_repository,"previous_input_sha256":args.previous_input_sha256,"rows":rows}
    payload = json.dumps(data,ensure_ascii=False,separators=(",",":")).replace("<","\\u003c")
    template = Path(__file__).with_name("fineweb2-review.html").read_text(encoding="utf-8")
    if template.count("/*__CORPUS__*/") != 1:
        raise ValueError("Missing review template data slot")
    _publish(args.output,template.replace("/*__CORPUS__*/",payload).encode())
    print(json.dumps({
        "sentences":len(rows),"flagged_sentences":sum(r["flagged"] for r in rows),
        "correction_units":sum(len(r["units"]) for r in rows),
        "units_with_alternatives":sum(bool(u["candidates"]) for r in rows for u in r["units"]),
        "alternatives":sum(len(u["candidates"]) for r in rows for u in r["units"]),
    },indent=2))


if __name__ == "__main__":
    main()
