"""Learn display-only reading defaults from completed corpus documents."""

from collections import Counter, defaultdict
import json
import re

from yomi_optional_readings import ARABIC_DIGITS


SUDACHI_READING_CHANGE = "Reading differs from prepared Sudachi"
MIN_DOCUMENTS = 2


def _contexts(units, position):
    surface = units[position]["surface"]
    left = units[position - 1]["surface"] if position else None
    right = units[position + 1]["surface"] if position + 1 < len(units) else None
    return (surface,), ("left", left, surface), ("right", surface, right)


def _has_separate_review(unit, names, key, first_readings, omissions):
    if any(option.get("kind") != "dictionary_decomposition" for option in unit.get("split_suggestions", ())):
        return True
    if any(unit.get(reason) for reason in ("review", "web_evidence",
                                           "dictionary_mismatch", "inflection_mismatch", "context_reading")):
        return True
    surface = unit["surface"]
    if ARABIC_DIGITS.fullmatch(surface) or surface in {"方", "行って"} or re.match(r"はい(?:[らりるれろ]|っ[たて])", surface):
        return True
    if any(unit["start"] < end and start < unit["end"] for start, end in names):
        return True
    return key.rsplit(":", 1)[0] in first_readings or key in omissions


def contextual_reading_defaults(bundle, index):
    """Map waiting positions to readings corroborated by the completed corpus."""
    def documents(state):
        for entry in index["documents"]:
            if entry["state"] != state:
                continue
            number = entry["number"]
            doc = json.loads((bundle / "documents" / f"{number}.json").read_bytes())
            if not doc.get("skipped"):
                yield number, doc

    first_readings = index.get("first_reading_cues", {})
    omissions = index.get("reading_omission_cues", {})
    waiting = {}
    for number, doc in documents("bulk"):
        for sentence in doc["sentences"]:
            if sentence["status"] not in ("draft", "boundary_review"):
                continue
            units = sentence.get("units", ())
            names = [name["span"] for name in sentence.get("known_names", ())]
            for i, unit in enumerate(units):
                if (unit.get("changes") != [SUDACHI_READING_CHANGE] or not unit.get("target")
                        or not unit.get("reading")):
                    continue
                key = f'{number}:{sentence["number"]}:{unit["start"]}:{unit["end"]}'
                if not _has_separate_review(unit, names, key, first_readings, omissions):
                    waiting[key] = unit["reading"], _contexts(units, i)
    if not waiting:
        return {}

    # Only histories for the current queue can affect the returned map.
    needed = {context for _, contexts in waiting.values() for context in contexts}
    counts = defaultdict(Counter)
    for _, doc in documents("completed"):
        observations = set()
        for sentence in doc["sentences"]:
            if sentence["status"] != "draft":
                continue
            units = sentence.get("units", ())
            for i, unit in enumerate(units):
                if unit.get("target") and unit.get("reading") and not unit.get("review"):
                    for context in _contexts(units, i):
                        if context in needed:
                            observations.add((context, unit["reading"]))
        for context, reading in observations:
            counts[context][reading] += 1

    defaults = {context: next(iter(readings)) for context, readings in counts.items()
                if len(readings) == 1 and readings.total() >= MIN_DOCUMENTS}
    matches = {}
    for key, (reading, (surface, left, right)) in waiting.items():
        neighbors = {defaults[context] for context in (left, right) if context in defaults}
        if neighbors == {reading} or (not neighbors and defaults.get(surface) == reading):
            matches[key] = reading
    return matches
