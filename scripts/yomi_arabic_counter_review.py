"""Human confirmation of Arabic-number counter readings, independent of API caches."""

from hashlib import sha256

from bccwj_ruby import width_key
from yomi_api_cache import json_bytes
from yomi_contextual_reading_defaults import SUDACHI_READING_CHANGE
from yomi_rendaku_review import (ARABIC_NUMERAL, ASTRA_COUNTER_REVIEW, CONTEXTUAL_COUNTERS,
                                 MIXED_COUNTER_NUMBER, UNCACHED_COUNTERS, counter_cache_number, expected_fun_reading)

FIRST_ARABIC_COUNTER = "アラビア数字と助数詞の初回確認"
FIXED_PLACE_VALUES = {"万", "億", "兆"}


def occurrences(doc, *, include_fixed=False):
    if doc.get("skipped"):
        return
    for row in doc["sentences"]:
        if row["status"] not in {"draft", "boundary_review"}:
            continue
        units = row.get("units", ())
        starts = {unit["start"] for unit in units}
        for left, right in zip(units, units[1:]):
            if not right.get("reading") or left["end"] != right["start"]:
                continue
            end = right["start"]
            number = width_key(left["surface"])
            mixed = MIXED_COUNTER_NUMBER.search(row["text"], 0, end)
            if mixed and mixed.start() in starts:
                number = width_key(mixed.group())
            elif not ARABIC_NUMERAL.fullmatch(number):
                continue
            surface = width_key(right["surface"])
            if surface in UNCACHED_COUNTERS or (not include_fixed and surface in FIXED_PLACE_VALUES):
                continue
            context = [width_key(row["text"]), end] if surface in CONTEXTUAL_COUNTERS else None
            normalized = number if context else counter_cache_number(number, surface)
            key = sha256(json_bytes([normalized, surface, right["reading"], context])).hexdigest()
            expected = expected_fun_reading(number, row["text"][right["end"]:]) if surface == "分" else None
            yield key, [doc["number"], row["number"], end], right, expected


def mark_arabic_counters(doc, ledger, reviewed):
    """True means reviewed. Lists reserve the first position and any replacements."""
    if doc.get("skipped") or doc["state"] not in {"bulk", "completed"}:
        return False
    texts = {row["number"]: row.get("text") for row in doc["sentences"]}
    confirmed = {(row["number"], *u["span"], u["surface"]): u["rendaku"]["reading"]
                 for row in reviewed["rows"] if row.get("text") == texts.get(row["number"])
                 for u in row.get("units", ())
                 if u.get("rendaku", {}).get("counter") and u["rendaku"].get("reading")}
    changed = False
    for key, location, unit, expected in occurrences(doc, include_fixed=True):
        if unit["surface"] in FIXED_PLACE_VALUES:
            if doc["state"] == "bulk":
                changes = [c for c in unit["changes"] if c not in {FIRST_ARABIC_COUNTER, ASTRA_COUNTER_REVIEW}]
                if changes != unit["changes"]:
                    unit["changes"] = changes
                    changed = True
            continue
        prior = confirmed.get((location[1], location[2], unit["end"], unit["surface"]))
        if not prior:
            continue
        if doc["state"] == "completed":
            ledger[key] = True
            continue
        if prior != unit["reading"]:
            continue
        changes = [c for c in unit["changes"] if c not in {FIRST_ARABIC_COUNTER, ASTRA_COUNTER_REVIEW}]
        if expected:
            # Context-specific 分 decisions do not need a first-occurrence reservation.
            if ledger.get(key) is not True:
                ledger.pop(key, None)
            if expected == prior:
                changes = [c for c in changes if c not in {SUDACHI_READING_CHANGE, "Reading review"}]
            else:
                changes.append(ASTRA_COUNTER_REVIEW)
        else:
            pending = ledger.setdefault(key, [])
            if pending is not True and location not in pending:
                pending.append(location)
            if pending is not True and pending[0] == location:
                changes.append(FIRST_ARABIC_COUNTER)
        if changes != unit["changes"]:
            unit["changes"] = changes
            changed = True
    return changed


def reconcile_arabic_counters(index, docs, load_doc, revision):
    """Move a skipped or corrected first point forward. Retire approved readings."""
    ledger = index.get("arabic_counter_reviews", {})
    before = {key: places[0] for key, places in ledger.items() if places is not True}
    if not before:
        return
    originals = {tuple(loc) for key in before for loc in ledger[key] if loc[0] in docs}
    if not originals:
        return
    current = {}
    for number, doc in docs.items():
        for key, loc, unit, _ in occurrences(doc):
            if tuple(loc) not in originals:
                continue
            if doc["state"] == "completed":
                ledger[key] = True
            elif doc["state"] in {"bulk", "detail"}:
                current[tuple(loc)] = key
    for key in before:
        if ledger[key] is True:
            continue
        remaining = [loc for loc in ledger[key] if loc[0] not in docs or current.get(tuple(loc)) == key]
        if remaining:
            ledger[key] = remaining
        else:
            del ledger[key]
    after = {key: places[0] for key, places in ledger.items() if places is not True}
    affected = {loc[0] for positions in (before, after) for key, loc in positions.items()
                if before.get(key) != after.get(key)}
    for entry in index["documents"]:
        number = entry["number"]
        if number not in affected or entry["state"] != "bulk":
            continue
        doc = docs.get(number) or load_doc(number)
        changed = False
        for key, loc, unit, _ in occurrences(doc):
            changes = [c for c in unit["changes"] if c != FIRST_ARABIC_COUNTER]
            if after.get(key) == loc:
                changes.append(FIRST_ARABIC_COUNTER)
            if changes != unit["changes"]:
                unit["changes"] = changes
                changed = True
        if changed:
            revision(doc)
            docs[number] = doc
            entry["revision"] = doc["revision"]
