"""Learn and apply explicit human voicing corrections without editing the API cache."""

from bccwj_ruby import collect_dictionary_evidence, project
from yomi_boundary_memory import EDIT_ACTIONS as BOUNDARY_EDITS
from yomi_rendaku_review import (ASTRA_COUNTER_REVIEW, FIRST_KANJI_COUNTER_REVIEW, HUMAN_RENDAKU_CONFLICT,
                                 READING_PROMPT, cache_key, confirmed_whole_key, counter_override_key, initial_alternatives,
                                 kanji_counter_from_override, kanji_counter_override, kanji_counter_review_key,
                                 whole_override_values)

EDIT_ACTIONS = {"reading", "replace_range", "replace_units"}
ASTRA_CHANGES = {"First review of rendaku", "Rendaku checked by Astra"}
READING_CHANGES = ASTRA_CHANGES | {"Reading differs from prepared Sudachi", "Reading review"}
COUNTER_WITHDRAWN = "漢数字と助数詞の読みの修正が取り消されました"
COUNTER_CHANGES = READING_CHANGES | {ASTRA_COUNTER_REVIEW, FIRST_KANJI_COUNTER_REVIEW, COUNTER_WITHDRAWN}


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


def counter_pairs(row):
    """Only reuse pairs whose two original annotations still match the review receipt."""
    units = row.get("units", ())
    for left, right in zip(units, units[1:]):
        receipt = left.get("kanji_counter_review_key")
        if (not receipt or receipt != right.get("kanji_counter_review_key") or left["end"] != right["start"]
                or not left["reading"] or not right["reading"]):
            continue
        args = left["surface"], right["surface"], left["reading"], right["reading"]
        # Even an irregular first reading can be corrected to a reusable ending.
        if receipt == kanji_counter_review_key(*args):
            yield left, right, counter_override_key(left["surface"], right["surface"])


def accept_counter(left, right):
    key = kanji_counter_review_key(left["surface"], right["surface"], left["reading"], right["reading"])
    for unit in (left, right):
        unit.update(kanji_counter_human=True, kanji_counter_review_key=key, context_reading=unit["reading"],
                    changes=[mark for mark in unit.get("changes", ()) if mark not in COUNTER_CHANGES],
                    review=[flag for flag in unit.get("review", ()) if flag != HUMAN_RENDAKU_CONFLICT])


def record_overrides(state, original_rows, docs, operations, lookup):
    """Collect final, source-exact reading edits and retract superseded votes."""
    by_row = {}
    for op in operations:
        if op["op"] in EDIT_ACTIONS | BOUNDARY_EDITS:
            key = op["doc"], op["sentence"]
            by_row.setdefault(key, []).append(op)
    revoked = {(op["doc"], op.get("sentence")) for op in operations if op["op"] in {"skip", "exclude", "revert"}}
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
        if (number, sentence) in revoked or (number, None) in revoked:
            continue
        previous = original_rows.get((number, sentence), {})
        before = previous.get("units", ())
        doc = docs.get(number, {})
        row = next((row for row in doc.get("sentences", ()) if row["number"] == sentence), {})
        if doc.get("skipped") or row.get("status") != "draft" or row.get("detail"):
            continue
        after = row.get("units", ())
        new = {(u["start"], u["end"], u["surface"]): i for i, u in enumerate(after)}
        edits = [op for op in ops if op["op"] in EDIT_ACTIONS]

        def edited(unit):
            return any(op["op"] == "replace_units" or op["span"][0] <= unit["start"] < unit["end"] <= op["span"][1]
                       for op in edits)

        for left, right, key in counter_pairs(previous):
            source = f'{number}:{sentence}:{left["start"]}:{right["end"]}'
            a, b = (new.get((u["start"], u["end"], u["surface"])) for u in (left, right))
            if a is None or b != a + 1:
                discard(source)
                continue
            changed = [u for u, v in ((left, after[a]), (right, after[b])) if u["reading"] != v["reading"]]
            if not changed:
                continue
            discard(source)
            if (not all(edited(u) for u in changed) or any(protected_reading(previous, u) for u in (left, right))
                    or any(not u["reading"] or protected_reading(row, u)
                           or set(u.get("review", ())) - {HUMAN_RENDAKU_CONFLICT} for u in (after[a], after[b]))):
                continue
            corrected = kanji_counter_override(left["surface"], right["surface"], after[a]["reading"], after[b]["reading"])
            if corrected and corrected[0] == key:
                overrides.setdefault(key, {})[source] = corrected[1]
                accept_counter(after[a], after[b])
        for i, unit in enumerate(before):
            start, end, surface = unit["start"], unit["end"], unit["surface"]
            if unit.get("kanji_counter_review_key") or not edited(unit):
                continue
            source = f"{number}:{sentence}:{start}:{end}"
            position = new.get((start, end, surface))
            if position is None:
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


def projected_choice(unit, reading, dictionary):
    evidence = collect_dictionary_evidence({unit["surface"]}, dictionary)
    _, ruby = project(unit["surface"], reading, evidence)
    if ruby:
        return dict(reading=reading, ruby=list(map(list, ruby)))


def replace_choice(row, unit, picked):
    old = unit["reading"]
    unit.update(**picked, choices=[picked, *(choice for choice in unit.get("choices", ())
                                             if choice["reading"] != picked["reading"])])
    unit.pop("split_suggestions", None)
    if row.get("dictionary"):
        row["dictionary"] = [badge for badge in row["dictionary"]
                             if badge["span"] != [unit["start"], unit["end"]]
                             or badge.get("kind") not in {"candidate", "proposed"}
                             or badge.get("approved_proposal") or badge["reading"] != old]


def flag_conflict(unit, values):
    flags = [flag for flag in unit.get("review", ()) if flag != HUMAN_RENDAKU_CONFLICT]
    if len(values) > 1:
        flags.append(HUMAN_RENDAKU_CONFLICT)
    if flags == unit.get("review", []):
        return False
    unit["review"] = flags
    return True


def refresh_counter(row, left, right, votes, dictionary):
    pair = (left, right)
    if any(protected_reading(row, u) or "Human review" in u.get("changes", ())
           or any(option.get("required") for option in u.get("split_suggestions", ())) for u in pair):
        return False
    values = set(votes.values())
    changed = False
    for unit in pair:
        if not values and unit.pop("kanji_counter_human", None):
            # Keep the displayed reading for review when the only correction was revoked.
            unit.setdefault("changes", []).append(COUNTER_WITHDRAWN)
            changed = True
        changed |= flag_conflict(unit, values)
    if len(values) != 1:
        return changed
    readings = kanji_counter_from_override(left["surface"], right["surface"], values.pop())
    if not readings:
        return changed
    # Validate both projections before changing either part. Visible kana stay unannotated.
    updates = []
    for unit, reading in zip(pair, readings, strict=True):
        if unit["reading"] != reading:
            if not unit.get("target") or not (choice := projected_choice(unit, reading, dictionary)):
                return changed
            updates.append((unit, choice))
    for unit, choice in updates:
        replace_choice(row, unit, choice)
    if updates or not all(u.get("kanji_counter_human") and not COUNTER_CHANGES.intersection(u.get("changes", ()))
                          for u in pair):
        accept_counter(left, right)
        changed = True
    return changed


def refresh_overrides(doc, overrides, dictionary, lookup):
    """Refresh pending annotations with exact matches and keep unrelated review flags."""
    if doc["state"] != "bulk" or doc.get("skipped"):
        return False
    changed = False
    for row in doc["sentences"]:
        if row["status"] not in {"draft", "boundary_review"}:
            continue
        units = row.get("units", ())
        for left, right, key in counter_pairs(row):
            changed |= refresh_counter(row, left, right, overrides.get(key, {}), dictionary)
        if row["status"] != "draft":
            continue
        for i, unit in enumerate(units):
            old = unit.get("reading")
            if (not old or not unit.get("target") or unit.get("kanji_counter_review_key")
                    or protected_reading(row, unit) or "Human review" in unit.get("changes", ())):
                continue
            key = pair_scope(row, units, i, lookup)
            values = set(overrides.get(key, {}).values()) if key else set()
            if not values:
                values = whole_override_values(unit["surface"], old, overrides)
            changed |= flag_conflict(unit, values)
            if len(values) != 1 or any(option.get("required") for option in unit.get("split_suggestions", ())):
                continue
            reading, = values
            if reading != old:
                if not (picked := projected_choice(unit, reading, dictionary)):
                    continue
                replace_choice(row, unit, picked)
                changed = True
            reasons = [reason for reason in unit.get("changes", ()) if reason not in READING_CHANGES]
            if (unit.get("context_reading"), unit.get("changes")) != (reading, reasons):
                unit.update(context_reading=reading, changes=reasons)
                changed = True
            if key and unit.get("rendaku_override_key") != key:
                unit["rendaku_override_key"] = key
                changed = True
    return changed
