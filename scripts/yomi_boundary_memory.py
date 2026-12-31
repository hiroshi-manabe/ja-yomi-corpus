"""Store source-exact human boundary choices and offer them in later reviews."""

from collections import defaultdict
from itertools import pairwise
import json
from pathlib import Path

from bccwj_ruby import collect_dictionary_evidence, katakana
from yomi_numeric_readings import local_numeric_boundary
from yomi_optional_readings import ARABIC_DIGITS

ROOT = Path(__file__).resolve().parents[1] / "local-data/review-import"
SEED = ROOT / "boundary-defaults.json"
# These boundaries depend on syntax, even when the reading is identical.
QUIET_CONNECTIVES = {"ので", "のに"}
LOCAL_KANA_CUTS = {"すると": (2,), "たかが": (2,), "どうして": (2, 3)}
EDIT_ACTIONS = {"split_reading", "split_dictionary_candidate", "join_dictionary_boundaries", "resolve_boundary",
                "replace_range", "replace_units"}


def read_history(state=None, *, directory=ROOT):
    if state is None:
        path = directory / "state.json"
        state = json.loads(path.read_bytes()) if path.is_file() else {}
    if "boundary_history" in state:
        return state["boundary_history"]
    path = directory / "boundary-defaults.json"
    return json.loads(path.read_bytes()) if path.is_file() else {}


def layout(units):
    return tuple((unit["surface"], unit["reading"]) for unit in units)


def span_key(parts):
    return "".join(surface for surface, _ in parts), katakana("".join(reading or "" for _, reading in parts))


def remembered_layouts(history):
    result = defaultdict(dict)
    for item in history.values():
        parts = tuple(map(tuple, item["after"]))
        # A reviewer can read 009 in a particular name. Replaying that split
        # would assign the reading to other occurrences without confirmation.
        if any(kana and ARABIC_DIGITS.fullmatch(word) for word, kana in parts):
            continue
        key = span_key(parts)
        if key[0] in LOCAL_KANA_CUTS or key[0] in QUIET_CONNECTIVES:
            continue
        if key[1] and not local_numeric_boundary(*key) and "".join(s for s, _ in item["before"]) == key[0]:
            before = tuple(surface for surface, _ in item["before"])
            result[key].setdefault(parts, set()).add(before)
    return result


def record_boundary_edits(state, previous, docs, operations):
    """Record explicit changes by source so later skips and reverts can withdraw them."""
    if "boundary_history" not in state and not SEED.is_file():
        return
    touched = defaultdict(list)
    revoked = set()
    for op in operations:
        action = op["op"]
        key = (op["doc"], op.get("sentence"))
        if action in {"skip", "exclude", "revert"}:
            revoked.add(key)
        elif (action in EDIT_ACTIONS and (action != "resolve_boundary" or op.get("join"))
              and (not op.get("group") or op.get("individual"))):
            touched[key].append(op)
    if not touched and not revoked:
        return
    history = dict(read_history(state))
    for source in tuple(history):
        number, sentence, a, b = map(int, source.split(":"))
        if (number, None) in revoked or (number, sentence) in revoked:
            del history[source]
        elif any(op["op"] == "replace_units" or
                 ("span" in op and a < op["span"][1] and op["span"][0] < b) or
                 any(a < cut < b for cut in op.get("cuts", ()))
                 for op in touched.get((number, sentence), ())):
            del history[source]
    for (number, sentence), ops in touched.items():
        doc = docs.get(number, {})
        row = next((r for r in doc.get("sentences", ()) if r["number"] == sentence), {})
        old_row = previous.get((number, sentence), {})
        if doc.get("skipped") or row.get("status") != "draft" or row.get("text") != old_row.get("text"):
            continue
        before = (old_row.get("restorable") or old_row).get("units", ())
        after = row.get("units", ())
        if not before or not after:
            continue
        old_cuts, new_cuts = ({0, *(u["end"] for u in value)} for value in (before, after))
        for a, b in pairwise(sorted(old_cuts & new_cuts)):
            if not any(a < cut < b for cut in old_cuts ^ new_cuts):
                continue
            if not any(op["op"] in {"replace_units", "resolve_boundary"} or
                       ("span" in op and op["span"][0] <= a < b <= op["span"][1]) or
                       any(a < cut < b for cut in op.get("cuts", ())) for op in ops):
                continue
            original, replacement = ([u for u in value if a <= u["start"] < u["end"] <= b]
                                     for value in (before, after))
            if replacement and not any(u.get("review") for u in replacement):
                if span_key(layout(replacement))[1]:
                    history[f"{number}:{sentence}:{a}:{b}"] = dict(before=layout(original), after=layout(replacement))
    if history or "boundary_history" in state:
        state["boundary_history"] = history


def boundary_choice(row, span):
    return next((choice for choice in row.get("learned_boundaries", ()) if choice["span"] == span), None)


def refresh_boundary_defaults(doc, remembered, dictionary, lookup, make_unit):
    if not remembered or doc["state"] != "bulk" or doc.get("skipped"):
        return []
    max_length = max(len(surface) for surface, _ in remembered)
    linked = defaultdict(list)
    for group in doc.get("repeated_expressions", ()):
        for number, a, b in group["occurrences"]:
            linked[number].append((a, b))
    reports = []
    for row in doc["sentences"]:
        choices = row.get("learned_boundaries", ())
        protected = row.get("dictionary_joins", ())
        if row["status"] != "draft" or (not protected and any(not choice.get("contextual") for choice in choices)):
            continue
        linked[row["number"]].extend(choice["span"] for choice in choices)
        units = row.get("units", [])
        consumed = 0
        for i in range(len(units)-1, -1, -1):
            if consumed and units[i]["end"] > consumed:
                continue
            start = units[i]["start"]
            stop = len(units)
            if consumed:
                stop = next(j for j, u in enumerate(units) if u["start"] == consumed)
            for j in range(i + 1, stop + 1):
                original = units[i:j]
                end = original[-1]["end"]
                if end - start > max_length or any(
                    u.get("review") or u.get("provisional_b") or (u.get("target") and not u.get("reading"))
                    or any(option.get("required") for option in u.get("split_suggestions", ()))
                    for u in original
                ):
                    break
                if any(start < b and a < end for a, b in linked[row["number"]]):
                    break
                current = layout(original)
                key = span_key(current)
                if key not in remembered:
                    continue
                variants = remembered[key]
                preferred = next(iter(variants)) if len(variants) == 1 else current
                # A split of のような into の|ような must not merge の|よう|な.
                # Conflicting choices stay available without changing the default.
                if len(variants) == 1 and tuple(s for s, _ in current) not in variants[preferred]:
                    continue
                if protected:
                    # Replace only the exact offered join. Preserve all other controls,
                    # including ambiguous history and overlapping multi-cut rules.
                    overlaps = [join for join in protected if join["start"] < end and start < join["end"]]
                    if (len(overlaps) != 1 or len(original) != 2 or len(preferred) != 1
                            or (overlaps[0]["start"], overlaps[0]["cut"], overlaps[0]["end"])
                            != (start, original[0]["end"], end)):
                        continue
                if variants == {current}:
                    continue
                options = {current: original}
                for variant in sorted(variants, key=repr):
                    if variant in options:
                        continue
                    evidence = collect_dictionary_evidence({surface for surface, _ in variant}, dictionary)
                    offset, mapped = start, []
                    try:
                        for surface, reading in variant:
                            unit = make_unit(surface, reading, offset, lookup, evidence)
                            mapped.append(dict(unit, changes=["Human boundary preference"]))
                            offset = unit["end"]
                    except ValueError:
                        continue
                    if offset == end and not any(u["review"] for u in mapped) and span_key(layout(mapped)) == key:
                        options[variant] = mapped
                if preferred not in options or len(options) < 2:
                    continue
                if protected:
                    remaining = [join for join in row["dictionary_joins"] if join not in overlaps]
                    if remaining:
                        row["dictionary_joins"] = remaining
                    else:
                        del row["dictionary_joins"]
                units[i:j] = options[preferred]
                consumed = start
                choice = dict(span=[start, end], alternatives=[v for k, v in options.items() if k != preferred])
                row.setdefault("learned_boundaries", []).insert(0, choice)
                reports.append(dict(sentence=row["number"], surface=key[0], reading=key[1],
                                    previous=current, default=preferred, conflict=len(variants)>1))
                break
    return reports
