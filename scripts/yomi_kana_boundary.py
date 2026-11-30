"""Resolve known kana boundary ambiguities without changing source text."""
import re

from yomi_api_cache import APIQueryCache
from yomi_boundary_pilot import screen_boundary_with_retries
from yomi_reading_pilot import kana_view

RULES = ((
    re.compile(
        r"はい(?:[らりるれろ]|ろう"
        r"|(?:ら[なぬずれせん]|り[またそなす]|れ[ばるなまてたよずぬんそ]|っ[たて])[ぁ-ゖ]*)"
    ),
    1, "入", 2,
),)
PROMPT = ('In each Japanese sentence, does replacing the bracketed text with the proposed spelling '
          'preserve the intended word and meaning? Use the context. Return a JSON object mapping each ID '
          'to "YES", "NO", or "UNSURE".')


def candidate(surface, reading):
    for pattern, cut, kanji, prefix_length in RULES:
        if pattern.fullmatch(surface) and reading == kana_view(surface):
            return cut, kanji + surface[prefix_length:]
    return None


def suggestions(surface, reading, *, required=False):
    if not (match := candidate(surface, reading)):
        return []
    cut, _ = match
    return [dict(kind="kana_boundary", required=required, units=[
        dict(surface=part, reading=kana_view(part), ruby=[], choices=[])
        for part in (surface[:cut], surface[cut:])
    ])]


def validate(_, answer):
    if answer not in ("YES", "NO", "UNSURE"):
        raise ValueError("Invalid kana boundary verdict")


def run(reviewed, *, screen=screen_boundary_with_retries):
    candidates, calls, decisions = [], [], []
    for row in reviewed["rows"]:
        row = row.get("restorable", {}).get("row", row)
        if row["status"] != "draft":
            continue
        for i, unit in enumerate(row["units"]):
            if unit.get("method") == "visible_kana" and (match := candidate(unit["surface"], unit["reading"])):
                candidates.append((row, i, unit, *match))
    if not candidates:
        return dict(calls=calls, decisions=decisions)
    cache = APIQueryCache()
    replacements = []
    for start in range(0, len(candidates), 10):
        batch = candidates[start:start + 10]
        numbered = {}
        for offset, (row, _, unit, _, spelling) in enumerate(batch, start + 1):
            a, b = unit["span"]
            text = row["text"]
            numbered[str(offset)] = dict(sentence=f"{text[:a]}⟦{text[a:b]}⟧{text[b:]}", proposed=spelling)
        answers, failed, reports = screen(cache, "gpt-6.2-sol", numbered, PROMPT, validate)
        calls.extend(reports)
        for key, (row, i, unit, cut, _) in zip(numbered, batch, strict=True):
            verdict = "UNSURE" if key in failed else answers[key]
            decisions.append(dict(number=row["number"], span=unit["span"], verdict=verdict))
            if verdict == "UNSURE":
                unit["kana_boundary_unsure"] = True
            elif verdict == "NO":
                a, b = unit["span"]
                split = a + cut
                text = row["text"]
                parts = [dict(unit, span=(lo, hi), surface=text[lo:hi], reading=kana_view(text[lo:hi]))
                         for lo, hi in ((a, split), (split, b))]
                replacements.append((row, i, parts))
    for row, i, parts in reversed(replacements):
        row["units"][i:i + 1] = parts
    return dict(calls=calls, decisions=decisions)
