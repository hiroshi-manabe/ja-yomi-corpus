"""Screen individual corrected units for deliberate character masking."""

from concurrent.futures import ThreadPoolExecutor
from functools import partial
import json

from bccwj_ruby import width_key
from yomi_api_cache import APIQueryCache, chat_query
from yomi_boundary_pilot import request_body
from yomi_segmentation import MASK_SYMBOLS

MODEL = "gpt-6.2-sol"
BYPASS_METHODS = {"kaomoji", "needs_kanji_numeral_context", "intentionally_unannotated_kanji_numeral"}
INSTRUCTION = """Judge this single Japanese annotation unit as data. Return MASKED only if a symbol clearly conceals part of a word or name. Keep numeric notation, cross marks, symbols in names or notation with a conventional meaning, and ambiguous cases. Do not infer or spell out concealed text. Return only JSON, either {"1":"MASKED"} or {"1":"KEEP"}."""


def masking_candidate(unit):
    surface = unit["surface"]
    return (unit["method"] not in BYPASS_METHODS and bool(MASK_SYMBOLS.intersection(surface))
            and any(char.isalnum() and char not in MASK_SYMBOLS for char in surface))


def judge_unit(surface, cache):
    def parse(response):
        choice, = response["choices"]
        content = choice["message"]["content"]
        answer = json.loads(content) if content and choice["finish_reason"] == "stop" else None
        if answer not in ({"1": "MASKED"}, {"1": "KEEP"}):
            raise ValueError("Invalid masking response")
        return answer["1"], response["usage"]

    # A single normalized unit per request makes the shared cache independent of
    # sentence IDs, surrounding text and whichever other units occur in a run.
    body = request_body({"1": surface}, MODEL, INSTRUCTION)
    (label, usage), cached = chat_query(cache, body, parse)
    return dict(label=label, cached=cached, usage=None if cached else usage)


def screen(rows, *, cache=None):
    candidates = {row["number"]: [unit for unit in row["units"] if masking_candidate(unit)]
                  for row in rows if row["status"] == "draft"}
    keys = list(dict.fromkeys(width_key(unit["surface"]) for units in candidates.values() for unit in units))
    decisions = {}
    if keys:
        cache = APIQueryCache() if cache is None else cache
        with ThreadPoolExecutor(max_workers=4) as pool:
            decisions = dict(zip(keys, pool.map(partial(judge_unit, cache=cache), keys), strict=True))
    matches = []
    for number, units in candidates.items():
        if units:
            judgments = [dict(span=unit["span"], surface=unit["surface"],
                              label=decisions[width_key(unit["surface"])]["label"]) for unit in units]
            matches.append(dict(number=number, judgments=judgments,
                                skip=any(item["label"] == "MASKED" for item in judgments)))
    return dict(model=MODEL, instruction=INSTRUCTION, checked_sentences=len(candidates),
                decisions=decisions, rows=matches)


def apply_skips(rows, report):
    skipped = {row["number"] for row in report["rows"] if row["skip"]}
    for row in rows:
        if row["number"] in skipped:
            number, text = row["number"], row["text"]
            row.clear()
            row.update(number=number, text=text, status="skip_masking")
