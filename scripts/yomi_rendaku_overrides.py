"""Learn and apply explicit human voicing corrections without editing the API cache."""

from bccwj_ruby import collect_dictionary_evidence, project
from yomi_rendaku_review import (HUMAN_RENDAKU_CONFLICT, READING_PROMPT, cache_key, confirmed_whole_key,
                                 initial_alternatives, whole_override_values)

EDIT_ACTIONS = {"reading", "replace_range", "replace_units"}
ASTRA_CHANGES = {"First review of rendaku", "Rendaku checked by Astra"}
READING_CHANGES = ASTRA_CHANGES | {"Reading differs from prepared Sudachi", "Reading review"}


def pair_scope(row, units, i, lookup):
    """Preserve the exact compound cache scope, including trailing kanji."""
    unit = units[i]
    if i == 0 or unit.get("rendaku_separate"):
        return None
    left = units[i - 1]
    if left["end"] != unit["start"] or not any(c.isalnum() for c in left["surface"]):
        return None
    if key := unit.get("rendaku_override_key"):
        return key
    if not ASTRA_CHANGES.intersection(unit.get("changes", ())):
        return None
    # Earlier Pages bundles marked the first verified compound but had no key.
    surface, reading = unit["surface"], unit["reading"]
    if not (alternatives := initial_alternatives(reading, lookup(surface))):
        return None
    start, middle, end = left["start"], unit["start"], unit["end"]
    text = row["text"]
    pair = dict(surface=surface, previous=left["surface"], draft=reading, alternatives=alternatives,
                span=[middle, end], compound="COMPOUND",
                marked=text[:start] + f"⟦{text[start:middle]}｜{text[middle:end]}⟧" + text[end:])
    if surface == "方" and reading in {"カタ", "ガタ"} and {"カタ", "ガタ"} <= set(lookup(surface)):
        pair["kata_compound_candidates"] = ["カタ", "ガタ"]
    return cache_key(pair, READING_PROMPT).hex()


def protected_reading(row, unit):
    return unit.get("web_evidence") or any(
        unit["start"] < end and start < unit["end"]
        for name in row.get("known_names", ()) for start, end in [name["span"]])


def record_overrides(state, original_rows, docs, operations, lookup):
    """Collect final, source-exact reading edits and retract superseded votes."""
    by_row = {}
    for op in operations:
        if op["op"] in EDIT_ACTIONS | {"revert"}:
            key = op["doc"], op["sentence"]
            by_row.setdefault(key, []).append(op)
    revoked = {(op["doc"], op.get("sentence")) for op in operations if op["op"] in {"skip", "exclude"}}
    if not by_row and not revoked:
        return False
    overrides = state.setdefault("rendaku_overrides", {})
    before_overrides = {key: dict(values) for key, values in overrides.items()}
    sources = {source: key for key, values in overrides.items() for source in values}

    def discard(source):
        if (key := sources.pop(source, None)) is not None:
            del overrides[key][source]
            if not overrides[key]:
                del overrides[key]

    for source in tuple(sources):
        number, sentence = map(int, source.split(":")[:2])
        if (number, None) in revoked or (number, sentence) in revoked:
            discard(source)
    for (number, sentence), ops in by_row.items():
        previous = original_rows.get((number, sentence), {})
        before = previous.get("units", ())
        doc = docs.get(number, {})
        row = next((row for row in doc.get("sentences", ()) if row["number"] == sentence), {})
        if doc.get("skipped") or row.get("status") != "draft" or row.get("detail"):
            continue
        after = row.get("units", ())
        new = {(u["start"], u["end"], u["surface"]): i for i, u in enumerate(after)}
        for i, unit in enumerate(before):
            start, end, surface = unit["start"], unit["end"], unit["surface"]
            covering = [op for op in ops if op["op"] in {"revert", "replace_units"}
                        or (op["span"][0] <= start and end <= op["span"][1])]
            if not covering:
                continue
            source = f"{number}:{sentence}:{start}:{end}"
            position = new.get((start, end, surface))
            if position is None or any(op["op"] == "revert" for op in covering):
                discard(source)
                continue
            replacement = after[position]
            old, reading = unit["reading"], replacement["reading"]
            if old == reading:
                continue
            discard(source)
            if not old or not reading or replacement.get("review") or protected_reading(previous, unit):
                continue
            key = None
            if (i and position and before[i - 1]["surface"] == after[position - 1]["surface"]
                    and before[i - 1]["start"] == after[position - 1]["start"]):
                if initial_alternatives(old, (reading,)) and reading in lookup(surface):
                    key = pair_scope(previous, before, i, lookup)
                    if key:
                        replacement["rendaku_override_key"] = key
            if not key:
                key = confirmed_whole_key(surface, old, reading, lookup)
            if key:
                overrides.setdefault(key, {})[source] = reading
    if not overrides:
        state.pop("rendaku_overrides", None)
    return overrides != before_overrides


def refresh_overrides(doc, overrides, dictionary, lookup):
    """Refresh pending annotations with exact matches and keep unrelated review flags."""
    if doc["state"] != "bulk" or doc.get("skipped"):
        return False
    changed = False
    for row in doc["sentences"]:
        if row["status"] != "draft":
            continue
        units = row.get("units", ())
        for i, unit in enumerate(units):
            old = unit.get("reading")
            if not old or not unit.get("target") or protected_reading(row, unit) or "Human review" in unit.get("changes", ()):
                continue
            flags = [flag for flag in unit.get("review", ()) if flag != HUMAN_RENDAKU_CONFLICT]
            key = pair_scope(row, units, i, lookup)
            values = set(overrides.get(key, {}).values()) if key else set()
            if not values:
                values = whole_override_values(unit["surface"], old, overrides)
            if len(values) > 1:
                flags.append(HUMAN_RENDAKU_CONFLICT)
            if flags != unit.get("review", []):
                unit["review"] = flags
                changed = True
            if len(values) != 1 or any(option.get("required") for option in unit.get("split_suggestions", ())):
                continue
            reading, = values
            if reading != old:
                evidence = collect_dictionary_evidence({unit["surface"]}, dictionary)
                _, ruby = project(unit["surface"], reading, evidence)
                if not ruby:
                    continue
                picked = dict(reading=reading, ruby=list(map(list, ruby)))
                unit.update(**picked, choices=[picked, *(choice for choice in unit.get("choices", ())
                                                         if choice["reading"] != reading)])
                unit.pop("split_suggestions", None)
                if row.get("dictionary"):
                    row["dictionary"] = [badge for badge in row["dictionary"]
                                         if badge["span"] != [unit["start"], unit["end"]]
                                         or badge.get("kind") not in {"candidate", "proposed"}
                                         or badge.get("approved_proposal") or badge["reading"] != old]
                changed = True
            reasons = [reason for reason in unit.get("changes", ()) if reason not in READING_CHANGES]
            if (unit.get("context_reading"), unit.get("changes")) != (reading, reasons):
                unit.update(context_reading=reading, changes=reasons)
                changed = True
            if key and unit.get("rendaku_override_key") != key:
                unit["rendaku_override_key"] = key
                changed = True
    return changed
