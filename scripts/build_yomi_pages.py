"""Build the public Pages reader from cleared annotation receipts."""
import argparse
import unicodedata
import re
from collections import Counter, defaultdict
from functools import cache
from hashlib import sha256
from itertools import chain, pairwise
import json
from pathlib import Path
from shutil import copyfile

from sudachipy import SplitMode
from yomi_local_defaults import alphabet_fallback, local_defaults
from yomi_reading_classifier import classifier_defaults
from yomi_reading_rules import tuned_defaults

from bccwj_full_b import EXCEPTIONS, numeric_form_key
from bccwj_ruby import (ALIGNMENT_FLAGS, COMPATIBILITY_SYMBOL_READINGS, KANA, add_distinct_reading_choices, add_review_reading_choices,
                        alignments, collect_dictionary_evidence, dictionary_readings, inflected_review_readings,
                        katakana, load_ruby_dictionary, project, width_key)
from fineweb_pilot import REVISION
from html_entities import FILTERED_HTML_ENTITY
from yomi_api_cache import json_bytes
from yomi_b_candidates import b_decisions, b_key, provisional_b_parts
from yomi_contextual_reading_defaults import SUDACHI_READING_CHANGE
from yomi_dictionary_reading_cues import dictionary_reading_annotations, reading_omission_cues
from yomi_dictionary_registration import disabled_pairs, dictionary_history, proposal_catalog, proposal_key, registration_base, registration_groups
from yomi_boundary_memory import LOCAL_KANA_CUTS, QUIET_CONNECTIVES
from yomi_kana_boundary import suggestions as kana_boundary_suggestions
from yomi_lexicon import REVIEWED, annotation_dictionary, corrected_reading
from yomi_repeated_expressions import groups as repeated_expression_groups
from yomi_name_readings import NAME_SEARCH_UNVERIFIED, name_parts, unverified_name_occurrences
from yomi_numeric_readings import CONTEXTUAL_NUMBERS, NATIVE_COUNTS, QUANTITY_PARTS
from yomi_optional_readings import ARABIC_DIGITS, CIRCLE_RUN, optional_reading_choices
from yomi_pages_search import build_search_index
from yomi_reading_pilot import (QUANTITY_READINGS, PROJECTED_LOCAL_READINGS, READING_KANA, indexed, at_kana_reading, kana_view, kilogram_reading, prepared_alphabet_readings,
                                reading_target, reading_view, resolved_reading_format_failure, sudachi_baseline_metadata)
from yomi_reading_review import confirmed_search_evidence, finalize_numeric_units, web_evidence_index
from yomi_arabic_counter_review import mark_arabic_counters
from yomi_rendaku_review import (COMPOUND_VOICING_EXEMPT, ASTRA_COUNTER_REVIEW, FIRST_KANJI_COUNTER_REVIEW, INITIAL_VOICING, KANJI_COUNTER_NUMBER,
                                 UNCACHED_COUNTERS, VOICING_ALTERNATIVES, counter_lookup, following_compound_kanji, initial_alternatives,
                                 expected_fun_reading, kanji_counter_review_key)
from yomi_segmentation import (ARABIC_NUMERAL, FIXED_EXPRESSION_READINGS, WEEKEND_DAY_LIST, checked_units, contextual_reading_defaults,
                               dated_weekday_symbols, few_days_readings, has_english_ordinal_suffix, is_label_separator, kaomoji_extensions,
                               prepare_annotation, range_day_readings, weekend_day_parts, weekend_day_readings)

APP = Path(__file__).resolve().parents[1] / "review-app"
ISSUE_URL = "https://github.com/hiroshi-manabe/ja-yomi-corpus-data/issues/new"
VISIBLE = {"draft", "skip_alphabet", "skip_email", "skip_url", "skip_source", "skip_masking", "boundary_review"}
FIRST_RENDAKU_REVIEW = "First review of rendaku"
FIRST_DICTIONARY_USE = "辞書登録後の初回使用"
FIRST_PROVISIONAL_B = "暫定B単位の初回確認"


def span_evidence_index(reviewed):
    """Index evidence that belongs to a whole expression, even across unit boundaries."""
    grouped = defaultdict(list)
    for group in reviewed.get("repeated_search_evidence", ()):
        if note := confirmed_search_evidence(group["web"], group["reading"]):
            for number, start, end in group["occurrences"]:
                grouped[number].append(dict(note, span=[start, end]))
    for row in reviewed.get("rows", ()):
        annotation = row.get("restorable", {}).get("row", row)
        for unit in annotation.get("units", ()):
            evidence = unit.get("name_evidence", {})
            if gloss := evidence.get("source_gloss"):
                note = dict(span=gloss["span"], reading=gloss["reading"], note_ja=gloss["note_ja"], sources=[])
            elif evidence.get("span") and (web := confirmed_search_evidence(evidence, evidence["reading"])):
                note = dict(web, span=list(evidence["span"]))
            else:
                continue
            if evidence.get("span"):
                note["whole_name"] = True
                grouped[row["number"]].insert(0, note)
            else:
                grouped[row["number"]].append(note)
    return grouped


def restore_name_note(annotation, parts, note, matches):
    """Replace component searches with one source, distinguishing an unallocated reading."""
    note = {key: value for key, value in note.items() if key != "whole_name"}
    start, end = note["span"]
    old = annotation.get("search_evidence", [])
    kept = [n for n in old if (matches and n == note) or not (start <= n["span"][0] and n["span"][1] <= end)]
    changed = False
    if matches:
        if note not in kept:
            kept.append(note)
    else:
        failed = next((u for u in parts if "name_reading_mismatch" in u.get("review", ())), None)
        if not failed:
            return None  # e.g. a subsequent manual reading change
        changed = failed.get("name_reading_mismatch") != note
        failed["name_reading_mismatch"] = note
    for unit in parts:
        changed |= unit.pop("web_evidence", None) is not None
        if matches:
            changed |= unit.pop("name_reading_mismatch", None) is not None
    if kept:
        annotation["search_evidence"] = kept
    else:
        annotation.pop("search_evidence", None)
    return changed or old != kept


def restore_confirmed_reading_searches(doc, reviewed, *, grouped=None):
    """Attach saved evidence to unchanged public readings, including restorable rows."""
    evidence = web_evidence_index(reviewed)
    if grouped is None:
        grouped = span_evidence_index(reviewed)
    if not evidence and not grouped:
        return 0
    texts = {row["number"]: row.get("text") for row in reviewed["rows"]}
    restored = 0
    for row in doc["sentences"]:
        if not row.get("text") or row["text"] != texts.get(row["number"]):
            continue
        for annotation in (row, row.get("restorable", {})):
            name_units = set()
            for note in grouped.get(row["number"], ()):
                start, end = note["span"]
                parts = [u for u in annotation.get("units", ()) if u["start"] < end and start < u["end"]]
                if (not parts or parts[0]["start"] != start or parts[-1]["end"] != end
                        or all(u["start"] in name_units for u in parts)):
                    continue
                matches = "".join(u.get("reading") or "" for u in parts) == note["reading"]
                if note.get("whole_name"):
                    if (changed := restore_name_note(annotation, parts, note, matches)) is not None:
                        name_units.update(u["start"] for u in parts)
                        restored += changed
                elif (matches and not any(u.get("review") for u in parts)
                      and note not in annotation.get("search_evidence", ())):
                    annotation.setdefault("search_evidence", []).append(note)
                    restored += 1
            for unit in annotation.get("units", ()):
                if (not unit.get("target") or unit.get("review") or unit.get("web_evidence")
                        or unit["start"] in name_units):
                    continue
                key = row["number"], (unit["start"], unit["end"]), unit["surface"], unit["reading"]
                if note := evidence.get(key):
                    unit["web_evidence"] = note
                    restored += 1
    return restored


def record_unconfirmed_reading_searches(doc, reviewed, notes):
    """Expose only spans of published provisional readings that had a search."""
    unresolved = {
        (record["number"], *record["span"], record["surface"], record["reading"])
        for record in reviewed.get("reading_review", {}).get("decisions", {}).values()
        if record["status"] == "review" and record.get("web", {}).get("search_count")
    }
    for row in doc["sentences"]:
        spans = []
        units = (row.get("restorable") or row).get("units", ())
        mismatches = [u["name_reading_mismatch"]["span"] for u in units if u.get("name_reading_mismatch")]
        for unit in units:
            if any(a <= unit["start"] and unit["end"] <= b for a, b in mismatches):
                continue
            key = row["number"], unit["start"], unit["end"], unit["surface"], unit["reading"]
            if NAME_SEARCH_UNVERIFIED in unit["review"] or (unit["reading"] and unit["review"] and key in unresolved):
                spans.append([unit["start"], unit["end"]])
        if spans:
            notes[str(row["number"])] = spans


def record_name_search_ranges(doc, drafts, ranges):
    """Publish only source offsets and verification status for actual name searches."""
    texts = {str(row["number"]): row["text"] for row in doc["sentences"] if row.get("text")}
    originals = {str(row["number"]): row.get("text") for row in drafts["rows"]}
    for receipt in drafts.get("name_readings", ()):
        for line in receipt["numbers"]:
            text = texts.get(line)
            if not text or text != originals.get(line):
                continue
            spans = {}
            for _, kana, span, lookup in name_parts(text, receipt["names"], line, include_unread=True):
                if lookup and lookup.get("search_count"):
                    verified = lookup.get("identity") == "MATCHED" and bool(kana)
                    spans[span] = spans.get(span, True) and verified
            if spans:
                ranges[line] = [[*span, ok] for span, ok in sorted(spans.items())]


def record_unverified_name_searches(doc, occurrences, notes):
    """Publish full-name offsets for the still-unverified reading units."""
    for row in doc["sentences"]:
        spans = occurrences.get(row["number"], ())
        if not spans:
            continue
        units = (row.get("restorable") or row).get("units", ())
        names = {name for (start, end), name in spans if any(
            unit["start"] < end and start < unit["end"] and NAME_SEARCH_UNVERIFIED in unit["review"]
            for unit in units)}
        if names:
            notes[str(row["number"])] = sorted(names)


def known_name_notes(drafts):
    """Recover provenance for names read without a search."""
    rows = indexed(drafts)
    notes = {}
    for receipt in drafts.get("name_readings", ()):
        names = receipt["names"]
        for line in receipt["numbers"]:
            row = rows[int(line)]
            units = {tuple(unit["span"]): unit for unit in row.get("units", ())}
            by_name = defaultdict(list)
            for (start, end), kana, name_span, evidence in name_parts(row["text"], names, line):
                decision = names[row["text"][slice(*name_span)]]["decision"]
                if evidence is None and decision in {"KNOWN", "STANDARD_SURNAME", "WIKIPEDIA"}:
                    by_name[name_span].append((start, end, kana))
            baseline = None
            for span, parts in sorted(by_name.items()):
                matching = [units.get((start, end), {}) for start, end, _ in parts]
                if (any(unit.get("method") == "verified_name" for unit in matching)
                        and all(unit.get("reading") == part[2] and unit.get("method") in {"verified_name", "visible_kana"}
                                for part, unit in zip(parts, matching, strict=True))):
                    note = dict(span=list(span), parts=list(map(list, parts)))
                    entry = names[row["text"][slice(*span)]]
                    if entry["decision"] == "WIKIPEDIA":
                        note.update(kind="wikipedia", support=entry["wikipedia"])
                    elif entry["decision"] == "STANDARD_SURNAME":
                        note["kind"] = "standard_surname"
                    elif row.get("sudachi_baseline"):
                        if baseline is None:
                            baseline = prepared_readings(row["sudachi_baseline"], spell_unknown=False)
                        overrides = [[a, b, prior] for a, b, kana in parts
                                     if (prior := baseline.get((a, b))) and prior != kana]
                        if overrides:
                            note["sudachi_overrides"] = overrides
                    notes.setdefault(row["number"], []).append(note)
    return notes


def set_known_name_notes(row, notes):
    readings = {(u["start"], u["end"], u["reading"]) for u in row.get("units", ())
                if not u["review"] and not u.get("web_evidence")}
    matched = []
    for note in notes:
        eligible = readings
        if note.get("kind") == "wikipedia":
            eligible = {(u["start"], u["end"], u["reading"]) for u in row.get("units", ())
                        if not u.get("web_evidence")}
        if all(tuple(part) in eligible for part in note["parts"]):
            matched.append(note)
        elif len(note["parts"]) > 1 and any(
                [unit["start"], unit["end"]] == note["span"]
                and any(option.get("kind") == "document_candidate" for option in unit.get("split_suggestions", ()))
                for unit in row.get("units", ())):
            whole = [*note["span"], "".join(part[2] for part in note["parts"])]
            if tuple(whole) in eligible:
                matched.append(dict(note, parts=[whole]))
    if matched == row.get("known_names", []):
        return False
    if matched:
        row["known_names"] = matched
    else:
        row.pop("known_names", None)
    return True


def refresh_known_name_notes(doc, notes):
    changed = False
    for row in doc["sentences"]:
        if names := notes.get(row["number"]):
            for annotation in (row, row.get("restorable", {})):
                changed |= set_known_name_notes(annotation, names)
    return changed


def reviewed_dictionary_forms(lexicon):
    return {
        (width_key(form["surface"]).lower(), form["reading"]): key
        for key, group in registration_groups(lexicon).items()
        if any(event["action"] in {"registered", "rejected"}
               for event in registration_base(group).get("registration_history", ()))
        for form in group if not form.get("disabled")
    }


def registered_usage_badges(baseline, units, forms, inflections):
    """Keep dictionary hits only where the final analysis still uses that unit."""
    final = {tuple(unit["span"]): unit["surface"] for unit in units}
    prepared = {a: (b, word) for a, b, word in baseline["units"]}
    badges = []
    for (a, b, surface), meta in zip(baseline.get("sudachi_b", ()), baseline.get("sudachi_meta", ())):
        pair = width_key(surface).lower(), meta["reading"]
        if not meta.get("user_dictionary") or pair not in forms:
            continue
        badge = dict(kind="registered", span=(a, b), surface=surface, reading=meta["reading"], review_registered=True)
        if final.get((a, b)) != surface:
            # A stem such as 相まっ can survive inside a prepared inflection 相まって.
            end, word = prepared.get(a, (a, ""))
            if pair not in inflections or end <= b or not word.startswith(surface) or final.get((a, end)) != word:
                continue
            badge["usage_span"] = (a, end)
        badges.append(badge)
    return badges


def mark_first_dictionary_uses(doc, forms, first_uses):
    """Reserve the first reviewable Sudachi use of each registered lemma."""
    if doc.get("skipped") or doc["state"] not in {"bulk", "completed"}:
        return False
    changed = False
    for row in doc["sentences"]:
        if row["status"] not in {"draft", "boundary_review"}:
            continue
        for badge in row.get("dictionary", ()):
            if badge["kind"] != "registered" or not badge.get("review_registered"):
                continue
            key = forms.get((width_key(badge["surface"]).lower(), badge["reading"]))
            if key is None or key in first_uses:
                continue
            start, end = badge.get("usage_span", badge["span"])
            unit = next((u for u in row.get("units", ()) if (u["start"], u["end"]) == (start, end)), None)
            if unit is None:
                continue
            if doc["state"] == "completed":
                first_uses[key] = True
            else:
                first_uses[key] = doc["number"]
                if FIRST_DICTIONARY_USE not in unit["changes"]:
                    unit["changes"].append(FIRST_DICTIONARY_USE)
                    changed = True
    return changed


def provisional_b_suggestion(parts):
    """Keep the reviewed component readings, including kana-only parts."""
    units = []
    for surface, reading in parts:
        target = reading_target(surface)
        ruby = [list(base) for base in project(surface, reading, {})[1]] if target else []
        choices = [dict(reading=reading, ruby=ruby)] if target else []
        units.append(dict(surface=surface, reading=reading, target=target, ruby=ruby, choices=choices))
    return dict(kind="provisional_b", units=units)


def refresh_provisional_b(doc, seen, decisions):
    """Keep one review point per pending B reading, in publication order.

    Only tagged Sudachi occurrences participate. A later one can take over if
    the first is skipped, excluded or corrected to a different reading.
    """
    changed = False
    bulk = doc["state"] == "bulk"
    for row in doc["sentences"]:
        active = bulk and not doc.get("skipped") and row["status"] in {"draft", "boundary_review"}
        for annotation in (row, row.get("restorable", {})):
            for unit in annotation.get("units", ()):
                options = unit.get("split_suggestions", ())
                previous = next((s for s in options if s.get("kind") == "provisional_b"), None)
                if (not unit.get("provisional_b") and not previous
                        and FIRST_PROVISIONAL_B not in unit.get("changes", ())):
                    continue
                before = unit.copy()
                pair = unit["surface"], unit["reading"]
                parts = provisional_b_parts(*pair) if bulk and pair[1] else ()
                key = b_key(*pair) if parts else None
                pending = key is not None and key not in decisions
                first = pending and active and annotation is row and key not in seen
                if not pending:
                    unit.pop("provisional_b", None)
                if first:
                    seen.add(key)
                    if FIRST_PROVISIONAL_B not in unit["changes"]:
                        unit["changes"] = [*unit["changes"], FIRST_PROVISIONAL_B]
                    if not previous or tuple((p["surface"], p["reading"]) for p in previous["units"]) != parts:
                        unit["split_suggestions"] = [provisional_b_suggestion(parts)]
                else:
                    unit["changes"] = [reason for reason in unit["changes"] if reason != FIRST_PROVISIONAL_B]
                    if previous:
                        other = [s for s in options if s.get("kind") != "provisional_b"]
                        if other:
                            unit["split_suggestions"] = other
                        else:
                            unit.pop("split_suggestions")
                changed |= unit != before
    return changed


def complete_first_dictionary_uses(doc, first_uses):
    for key, document in first_uses.items():
        if document is not True and document == doc["number"]:
            first_uses[key] = True
    for row in doc["sentences"]:
        for annotation in (row, row.get("restorable", {})):
            for unit in annotation.get("units", ()):
                if FIRST_DICTIONARY_USE in unit["changes"]:
                    unit["changes"].remove(FIRST_DICTIONARY_USE)


def refresh_kaomoji(doc):
    """Repair saved face spans without regenerating the surrounding annotation."""
    changed = False
    for row in doc["sentences"]:
        for annotation in (row, row.get("restorable", {})):
            if not (units := annotation.get("units")):
                continue
            text = row["text"]
            faces = [(u["start"], u["end"]) for u in units if u["reading"] == "カオモジ" and not u["target"]]
            separators = [span for span in faces if is_label_separator(text, *span)]
            for start, end in chain(separators, kaomoji_extensions(text, faces)):
                first = next((i for i, u in enumerate(units) if u["start"] == start), None)
                last = next((i for i, u in enumerate(units) if u["end"] == end), None)
                if first is None or last is None:
                    continue
                separator = (start, end) in separators
                parts = ([[i, i + 1, text[i]] for i in range(start, end)] if separator
                         else [[start, end, text[start:end]]])
                if tentative := annotation.get("tentative_boundary"):
                    spans = tentative["units"]
                    left = next((i for i, (a, _, _) in enumerate(spans) if a == start), None)
                    right = next((i for i, (_, b, _) in enumerate(spans) if b == end), None)
                    if left is None or right is None:
                        continue
                    spans[left:right+1] = parts
                units[first:last+1] = [dict(start=a, end=b, surface=s, reading=None if separator else "カオモジ",
                                            target=False, ruby=[], choices=[], changes=[], review=[]) for a, b, s in parts]
                changed = True
    return changed


def missing_kana_number_split(unit):
    """Recover an unread kana–number unit without assigning a numeral reading."""
    if unit.get("reading") is not None or not unit.get("target"):
        return None
    if any(choice["reading"] is None for choice in unit.get("choices", ())) and not unit.get("review"):
        return None
    surface = unit["surface"]
    numeral = ARABIC_NUMERAL.search(surface)
    if not numeral or numeral.end() != len(surface) or not numeral.start():
        return None
    left = surface[:numeral.start()]
    kana = kana_view(left)
    if not READING_KANA.fullmatch(kana) or not kana.strip("ー") or reading_target(left):
        return None
    return dict(kind="missing_kana_number", units=[
        dict(surface=left, reading=kana, ruby=[], choices=[]),
        dict(surface=numeral[0], reading=None, ruby=[], choices=[]),
    ])


def refresh_missing_kana_number_splits(doc):
    changed = False
    for row in doc["sentences"]:
        for annotation in (row, row.get("restorable", {})):
            for unit in annotation.get("units", ()):
                if option := missing_kana_number_split(unit):
                    options = unit.setdefault("split_suggestions", [])
                    if option not in options:
                        options.append(option)
                        changed = True
    return changed


def joined_inflection_choices(unit, parts, lookup):
    if ("".join(part["surface"] for part in parts) != unit["surface"]
            or any(not part.get("reading") for part in parts)
            or "".join(part["reading"] for part in parts) != unit["reading"]):
        return
    for i, part in enumerate(parts):
        candidates = inflected_review_readings(part["surface"], lookup)
        for choice in part.get("choices", ()):
            if choice["reading"] not in candidates or choice["reading"] == part["reading"]:
                continue
            selected = [*parts[:i], choice, *parts[i + 1:]]
            ruby, cursor = [], 0
            for original, item in zip(parts, selected, strict=True):
                ruby.extend([cursor + a, cursor + b, kana] for a, b, kana in item.get("ruby", ()))
                cursor += len(original["surface"])
            yield dict(reading="".join(item["reading"] for item in selected), ruby=ruby)


def prepare_digit_splits(doc, lookup, extra=()):
    """Keep readings for the pieces next to digit runs, even for rare model numbers."""
    seen = defaultdict(list)
    surfaces = set(extra)
    for row in doc["sentences"]:
        for unit in (row.get("restorable") or row).get("units", ()):
            word = unit["surface"]
            if reading := unit.get("reading"):
                seen[word].append(reading)
            if ARABIC_DIGITS.search(word):
                surfaces.add(word)
    changed = False
    for surface in sorted(surfaces):
        pieces = ARABIC_DIGITS.split(surface)
        if len(pieces) == 1:
            continue
        for part in filter(None, pieces):
            if len(part) > 32 or not reading_target(part):
                continue
            words = doc.setdefault("split_readings", {})
            normalized = unicodedata.normalize("NFKC", part)
            letter = alphabet_fallback(normalized.upper() if len(normalized) == 1 else normalized)
            options = [*words.get(part, ()), *seen[part], *lookup(part), letter, QUANTITY_READINGS.get(normalized)]
            values = list(dict.fromkeys(k for k in options if k and READING_KANA.fullmatch(k)))
            if values and values != words.get(part):
                words[part] = values
                changed = True
    return changed


def refresh_review_reading_choices(doc, lookup):
    changed = prepare_digit_splits(doc, lookup)
    for row in doc["sentences"]:
        for annotation in (row, row.get("restorable", {})):
            for unit in annotation.get("units", ()):
                changed |= add_review_reading_choices(unit, lookup)
                for option in unit.get("split_suggestions", ()):
                    parts = option["units"]
                    for part in parts:
                        changed |= add_review_reading_choices(part, lookup)
                    if option.get("kind") in {"dictionary_candidate", "document_candidate"}:
                        changed |= add_distinct_reading_choices(unit, joined_inflection_choices(unit, parts, lookup))
    return changed


def refresh_reading_requirements(doc):
    """Recover reading targets in old bundles and flag required readings that are missing."""
    changed = False
    for row in doc["sentences"]:
        if not row.get("text"):
            continue
        dated_symbols = dated_weekday_symbols(row["text"])
        for annotation in (row, row.get("restorable", {})):
            for unit in annotation.get("units", ()):
                before = unit.get("target", False), unit.get("review", [])
                flags = [flag for flag in before[1] if flag not in {
                    "numeric_reading_unverified", "missing_required_ruby"}]
                if not unit.get("reading"):
                    surface = unit["surface"]
                    if CIRCLE_RUN.fullmatch(surface) or ARABIC_NUMERAL.fullmatch(surface):
                        if before[0]:
                            unit["target"] = False
                    elif reading_target(surface) or (unit.get("start"), unit.get("end")) in dated_symbols:
                        unit["target"] = True
                optional = any(choice["reading"] is None for choice in unit.get("choices", ()))
                if unit.get("target") and not unit.get("reading") and (not optional or flags):
                    flags.append("missing_required_ruby")
                if before != (unit.get("target", False), flags):
                    unit["review"] = flags
                    changed = True
    return changed


def refresh_compatibility_symbol_readings(doc):
    """Fill omitted symbol ruby in published data and already prepared batches."""
    added = Counter()
    for row in doc["sentences"]:
        dated_symbols = dated_weekday_symbols(row.get("text", ""))
        for annotation in (row, row.get("restorable", {})):
            for unit in annotation.get("units", ()):
                surface = unit["surface"]
                default = COMPATIBILITY_SYMBOL_READINGS.get(surface) or dated_symbols.get((unit.get("start"), unit.get("end")))
                if not unit.get("reading") and (at_reading := at_kana_reading(surface)):
                    default = at_reading
                if not default or unit.get("ruby"):
                    continue
                reading = unit.get("reading") or default
                ruby = [[0, len(surface), reading]]
                if "@" in surface or "＠" in surface:
                    pos = surface.replace("＠", "@").index("@")
                    ruby = [[pos, pos + 1, "アット"]]
                choices = [choice for choice in unit.get("choices", ()) if choice["reading"] not in {None, reading}]
                unit.update(reading=reading, target=True, ruby=ruby,
                            choices=[dict(reading=reading, ruby=ruby), *choices],
                            review=[flag for flag in unit.get("review", ())
                                    if flag not in ALIGNMENT_FLAGS and flag != "missing_required_ruby"])
                add_review_reading_choices(unit, lambda _: ())
                added[surface] += 1
    return added


def refresh_ruby_alignments(documents):
    """Apply the current placement rules while preserving the saved readings and other flags."""
    pending = []
    for doc in documents:
        for row in doc["sentences"]:
            for annotation in (row, row.get("restorable", {})):
                for unit in annotation.get("units", ()):
                    if not unit["target"] or not unit["reading"] or "visible_kana_mismatch" in unit["review"]:
                        continue
                    flags = ALIGNMENT_FLAGS.intersection(unit["review"])
                    whole = not KANA.search(katakana(unit["surface"]))
                    if whole or (flags and not unit["ruby"]):
                        pending.append((doc["number"], unit, flags, whole))

    mixed = {unit["surface"] for _, unit, _, whole in pending if not whole}
    evidence = collect_dictionary_evidence(mixed, annotation_dictionary()) if mixed else {}
    ruby_dictionary = load_ruby_dictionary() if mixed else {}

    @cache
    def placements(surface, reading):
        # Only an explicitly reviewed digit run reaches this pass as a target.
        if ARABIC_DIGITS.fullmatch(surface):
            return [[0, len(surface), reading]]
        return list(map(list, project(surface, reading, evidence, ruby_dictionary=ruby_dictionary)[1]))

    changed = set()
    for number, unit, flags, whole in pending:
        surface = unit["surface"]
        reading = unit["reading"]
        ruby = placements(surface, reading)
        if ruby and (ruby != unit["ruby"] or flags):
            unit["ruby"] = ruby
            unit["review"] = [flag for flag in unit["review"] if flag not in flags]
            changed.add(number)
        for choice in unit["choices"]:
            if choice["reading"] and (whole or not choice["ruby"]):
                bases = placements(surface, choice["reading"])
                if bases and choice["ruby"] != bases:
                    choice["ruby"] = bases
                    changed.add(number)
    return changed


def clear_exempt_rendaku(unit):
    """Drop only compound review metadata from previously prepared units."""
    if unit["surface"] not in COMPOUND_VOICING_EXEMPT:
        return False
    changes = [c for c in unit["changes"] if c not in {FIRST_RENDAKU_REVIEW, "Rendaku checked by Astra"}]
    if changes == unit["changes"] and "rendaku_override_key" not in unit:
        return False
    unit.pop("rendaku_override_key", None)
    unit.update(changes=changes, rendaku_separate=True)
    return True


def mark_first_rendaku_reviews(doc, reviewed, seen):
    """Track published compound readings independently of the API cache."""
    if doc.get("skipped"):
        return False
    changed = False
    source = indexed(reviewed)
    for row in doc["sentences"]:
        if row["status"] not in {"draft", "boundary_review"}:
            continue
        original = source.get(row["number"], {})
        if original.get("text") != row["text"]:
            continue
        original_units = original.get("units", ())
        pairs = {tuple(right["span"]): (left, right)
                 for left, right in zip(original_units, original_units[1:])
                 if right.get("rendaku", {}).get("reading") and not right["rendaku"].get("counter")
                 and right["rendaku"].get("source") != "human_override"}
        units = row.get("units", ())
        for left, right in zip(units, units[1:]):
            if right["surface"] in COMPOUND_VOICING_EXEMPT:
                changed |= clear_exempt_rendaku(right)
                continue
            pair = pairs.get((right["start"], right["end"]))
            if not pair or left["end"] != right["start"]:
                continue
            old_left, old_right = pair
            if (left["start"] != old_left["span"][0] or left["surface"] != old_left["surface"] or
                    right["surface"] != old_right["surface"] or right["reading"] != old_right["rendaku"]["reading"]):
                continue
            signature = [width_key(left["surface"]), width_key(right["surface"]), right["reading"]]
            if suffix := following_compound_kanji(left["surface"], right["surface"], row["text"][right["end"]:]):
                signature.append(suffix)
            key = sha256(json_bytes(signature)).hexdigest()
            changes = [reason for reason in right["changes"] if reason != "Rendaku checked by Astra"]
            if key not in seen and FIRST_RENDAKU_REVIEW not in changes:
                changes.append(FIRST_RENDAKU_REVIEW)
            seen.add(key)
            if changes != right["changes"]:
                right["changes"] = changes
                changed = True
    return changed


def mark_first_kanji_counter_reviews(doc, seen, reviewed=None):
    """Mark the first visible pair of readings independently of Astra's cache."""
    if doc.get("skipped") or doc.get("state") not in {"bulk", "detail"}:
        return False
    originals = indexed(reviewed) if reviewed is not None else {}
    changed = False
    for row in doc["sentences"]:
        if row["status"] not in {"draft", "boundary_review"}:
            continue
        original = originals.get(row["number"], {})
        confirmed = {(u["span"][0], u["span"][1], u["surface"], u["reading"])
                     for u in original.get("units", ())
                     if u.get("rendaku", {}).get("counter") and u["rendaku"].get("reading") == u["reading"]
                     and original.get("text") == row["text"]}
        units = row.get("units", ())
        matched = {}
        for i, (left, right) in enumerate(zip(units, units[1:])):
            numeral, counter = width_key(left["surface"]), width_key(right["surface"])
            if (left["end"] != right["start"] or not KANJI_COUNTER_NUMBER.fullmatch(numeral)
                    or not (left["reading"] and right["reading"])):
                continue
            key = kanji_counter_review_key(numeral, counter, left["reading"], right["reading"])
            if not (all(u.get("kanji_counter_review_key") == key for u in (left, right))
                    or all((u["start"], u["end"], u["surface"], u["reading"]) in confirmed for u in (left, right))):
                continue
            if all(u.get("kanji_counter_human") for u in (left, right)):
                label = None
            elif counter in UNCACHED_COUNTERS:
                label = ASTRA_COUNTER_REVIEW
            else:
                occurrence = [doc["number"], row["number"], right["start"]]
                label = FIRST_KANJI_COUNTER_REVIEW if seen.setdefault(key, occurrence) == occurrence else None
            matched[i] = key, label
            if (counter == "分" and not right.get("kanji_counter_human")
                    and (expected := expected_fun_reading(numeral, row["text"][right["end"]:]))):
                label = None if right["reading"] == expected else ASTRA_COUNTER_REVIEW
            matched[i + 1] = key, label
        for i, unit in enumerate(units):
            if i not in matched:
                if unit.pop("kanji_counter_review_key", None):
                    unit.pop("kanji_counter_human", None)
                    unit["changes"] = [reason for reason in unit["changes"] if reason != FIRST_KANJI_COUNTER_REVIEW]
                    changed = True
                continue
            key, label = matched[i]
            changes = [reason for reason in unit["changes"] if reason not in {
                ASTRA_COUNTER_REVIEW, FIRST_KANJI_COUNTER_REVIEW, SUDACHI_READING_CHANGE, "Reading review"}]
            if label:
                changes.append(label)
            if changes != unit["changes"] or unit.get("kanji_counter_review_key") != key:
                unit.update(changes=changes, kanji_counter_review_key=key)
                changed = True
    return changed


def strip_standalone_zero_ruby(row):
    for unit in row.get("units", ()):
        if CIRCLE_RUN.fullmatch(unit["surface"]):
            unit.update(reading=None, target=False, ruby=[], choices=[], review=[])
            unit["changes"] = [reason for reason in unit.get("changes", ()) if reason == "Boundary correction"]
            for field in ("context_reading", "split_suggestions", "web_evidence"):
                unit.pop(field, None)


def split_existing_weekend_day_lists(row):
    units = []
    for unit in row.get("units", ()):
        surface = unit["surface"]
        match = WEEKEND_DAY_LIST.fullmatch(surface)
        if match is None:
            units.append(unit)
            continue
        offset = unit["start"]
        for start, end, reading in weekend_day_parts(match):
            ruby = [[0, end - start, reading]] if reading else []
            units.append(dict(start=offset + start, end=offset + end, surface=surface[start:end],
                              reading=reading, target=bool(reading), ruby=ruby,
                              choices=[dict(reading=reading, ruby=ruby)] if reading else [],
                              changes=[], review=[]))
    if "units" in row:
        row["units"] = units


def ranked(readings, current, history):
    pending = sorted(set(readings) - {current}, key=lambda kana: (-history[kana], kana))
    result = [current] if current else []
    while pending or result:
        head = result[-1] if result else pending.pop(0)
        if not result:
            result.append(head)
        variants = [kana for kana in pending if kana[1:] == head[1:]
                    and kana[0] in VOICING_ALTERNATIVES.get(head[0], ())]
        variants.sort(key=lambda kana: ("unvoiced", "voiced", "semi_voiced").index(INITIAL_VOICING[kana[0]]))
        result.extend(variants)
        pending = [kana for kana in pending if kana not in variants]
        if not pending:
            break
        result.append(pending.pop(0))
    return result


NUMERAL_DEFAULTS = dict(zip("一二三四五六七八九十百千万億兆",
                            "イチ ニ サン ヨン ゴ ロク ナナ ハチ キュウ ジュウ ヒャク セン マン オク チョウ".split(), strict=True))


def quantity_alternative(left, right, reading, lookup):
    if left + right in {"一人", "二人"}:
        return ("ヒト" if left == "一" else "フタ"), "リ"
    if known := QUANTITY_PARTS.get(left + right):
        return known[0]
    counters = list(lookup(right))
    numerals = list(lookup(left))
    if left in NUMERAL_DEFAULTS:
        numerals.insert(0, NUMERAL_DEFAULTS[left])
    preferred = {"人": "ニン", "里": "リ", "合": "ゴウ", "葉": "ヨウ", "朱": "シュ", "尾": "ビ"}
    if right in preferred:
        counters.insert(0, preferred[right])
    if right == "色":
        counters = ["ショク"]
    if not counters:
        return None
    for k in counters:
        if k and reading.endswith(k) and (reading[:-len(k)] in numerals and right not in preferred or
                                          len(left) > 1 and len(reading) > len(k)):
            return reading[:-len(k)], k
    if numerals:
        return numerals[0], counters[0]


CONTEXTUAL_SURFACE = re.compile("|".join(map(re.escape, sorted(
    {*LOCAL_KANA_CUTS, *CONTEXTUAL_NUMBERS}, key=len, reverse=True))))


def quiet_connective_spans(text, prepared, actual):
    """Accept only a change to the internal cut, preserving both outer boundaries."""
    accepted = set()
    for a, b in prepared:
        if text[a:b] in QUIET_CONNECTIVES and (a, a + 1) in actual and (a + 1, b) in actual:
            accepted.update(((a, a + 1), (a + 1, b)))
        elif (b == a + 1 and (b, b + 1) in prepared and (a, b + 1) in actual
              and text[a:b + 1] in QUIET_CONNECTIVES):
            accepted.add((a, b + 1))
    return accepted


def remove_connective_choices(doc):
    """Retire both contextual toggles and pre-contextual history suggestions."""
    changed = False
    if doc["state"] == "bulk":
        for original in doc["sentences"]:
            row = original.get("restorable") or original
            choices = row.get("learned_boundaries", [])
            keep = [c for c in choices if original["text"][slice(*c["span"])] not in QUIET_CONNECTIVES]
            if len(keep) != len(choices):
                changed = True
                if keep:
                    row["learned_boundaries"] = keep
                else:
                    del row["learned_boundaries"]
    return changed


def refresh_contextual_boundary_choices(doc, lookup, is_counter=None):
    """Offer local quantity and connective splits without changing the current units or their reading."""
    if doc["state"] != "bulk" or doc.get("skipped"):
        return False
    linked = defaultdict(list)
    for group in doc.get("repeated_expressions", ()):
        for sid, a, b in group["occurrences"]:
            linked[sid].append((a, b))

    def part(surface, reading):
        if katakana(surface) == reading:
            return dict(surface=surface, reading=reading, target=False, ruby=[], choices=[])
        choices = [dict(reading=k, ruby=[[0, len(surface), k]]) for k in ranked(lookup(surface), reading, Counter())]
        return dict(surface=surface, reading=reading, ruby=choices[0]["ruby"], choices=choices)

    changed = remove_connective_choices(doc)
    for original in doc["sentences"]:
        row = original.get("restorable") or original
        if row["status"] != "draft" or row.get("dictionary_joins"):
            continue
        previous = row.get("learned_boundaries", [])
        choices = [c for c in previous if not c.get("contextual")]
        occupied = linked[original["number"]] + [c["span"] for c in choices]
        occupied.extend(d["span"] for d in row.get("dictionary", ()) if d["kind"] in {"candidate", "proposed"})
        units = row.get("units", ())
        for i, unit in enumerate(units):
            start = unit["start"]
            word = unit["surface"]
            match = re.fullmatch(r"([一二三四五六七八九十百千万億兆]+)([^一二三四五六七八九十百千万億兆]+)", word)
            if (is_counter and match and word not in CONTEXTUAL_NUMBERS and unit.get("reading")
                    and not unit.get("provisional_b") and not unit.get("split_suggestions")
                    and not any(start < b and a < unit["end"] for a, b in occupied)
                    and is_counter(match[2])):
                left, right = match.groups()
                if reading_target(right) and (pair := quantity_alternative(left, right, unit["reading"], lookup)):
                    choices.append(dict(span=[start, unit["end"]], contextual=True,
                                        alternatives=[[part(left, pair[0]), part(right, pair[1])]]))
                    occupied.append((start, unit["end"]))
            text = original["text"]
            match = CONTEXTUAL_SURFACE.match(text, start)
            if not match or (match[0][0] == "一" and start and text[start - 1].isnumeric()):
                continue
            surface = match[0]
            local_cuts = LOCAL_KANA_CUTS.get(surface)
            syllables = katakana(surface) if local_cuts else CONTEXTUAL_NUMBERS[surface]
            end = start + len(surface)
            parts = [u for u in units[i:i + len(surface)] if u["start"] < end]
            if (parts[-1]["end"] != end or "".join(u["surface"] for u in parts) != surface
                    or any(start < b and a < end for a, b in occupied)
                    or any(u.get("provisional_b") or u.get("split_suggestions") for u in parts)):
                continue
            if any(u.get("reading") != "".join(syllables[u["start"]-start:u["end"]-start]) for u in parts):
                continue
            # Include intermediate layouts so either slash can be toggled independently.
            alternatives = []
            available = local_cuts or range(1, len(surface))
            current = [u["end"] - start for u in parts[:-1]]
            if any(cut not in available for cut in current):
                continue
            for mask in range(1 << len(available)):
                cuts = [cut for bit, cut in enumerate(available) if mask & (1 << bit)]
                if cuts == current:
                    continue
                alternatives.append([part(surface[a:b], "".join(syllables[a:b]))
                                     for a, b in pairwise([0, *cuts, len(surface)])])
            choices.append(dict(span=[start, end], contextual=True, alternatives=alternatives))
            occupied.append((start, end))
        if previous != choices:
            if choices:
                row["learned_boundaries"] = choices
            else:
                row.pop("learned_boundaries")
            changed = True
    return changed


def prepared_readings(source_row, lookup=lambda _: (), *, spell_unknown=True, tuned=True):
    """Read the deterministic units using Sudachi and the numeric rules."""
    raw = {start: (end, corrected_reading(surface, katakana(meta.get("prepared_reading", meta["reading"]))))
           for (start, end, surface), meta in zip(source_row.get("sudachi_b", ()), source_row.get("sudachi_meta", ()))}
    numeric_suffixes = {}
    for start, end, surface in source_row.get("sudachi_b", ()):
        if start not in raw:
            continue
        if (numeral := ARABIC_NUMERAL.match(surface)) and numeral.end() < len(surface):
            numeric_suffixes[start + numeral.end(), end] = raw[start][1]
        if surface.endswith("日間") and (surface == "日間" or ARABIC_NUMERAL.match(surface)):
            numeric_suffixes[end - 1, end] = raw[start][1]
    units = source_row["units"]
    text = "".join(surface for _, _, surface in units)
    prepared_defaults = local_defaults(text, units)
    prepared_defaults.update(prepared_alphabet_readings(text))
    prepared_defaults.update(contextual_reading_defaults(text, units))
    prepared_defaults.update(weekend_day_readings(text))
    prepared_defaults.update(dated_weekday_symbols(text))
    prepared_defaults.update(range_day_readings(text, units))
    prepared_defaults.update(few_days_readings(units))
    result = {}
    for start, end, surface in units:
        span = start, end
        if reading := (COMPATIBILITY_SYMBOL_READINGS.get(surface) or at_kana_reading(surface) or kilogram_reading(surface)
                       or FIXED_EXPRESSION_READINGS.get(surface, prepared_defaults.get(span))):
            result[span] = reading
            continue
        if surface in {"一昨日", "一昨年"} and (start not in raw or raw[start][0] != end):
            # The individual fragments do not establish a reading of the merged word.
            continue
        # Joining fragments such as 2 and 1st does not make their raw readings a reading of 21st.
        if (start not in raw or raw[start][0] != end) and (numeral := ARABIC_NUMERAL.match(surface)):
            if numeral.end() + 2 == len(surface) and has_english_ordinal_suffix(surface, 0, numeral.end()):
                if len(candidates := lookup(surface)) == 1:
                    result[span] = candidates[0]
                continue
        cursor, readings = start, []
        while cursor < end and cursor in raw:
            stop, reading = raw[cursor]
            if not cursor < stop <= end or not READING_KANA.fullmatch(reading):
                break
            readings.append(reading)
            cursor = stop
        if cursor == end:
            result[span] = "".join(readings)
        allowed = EXCEPTIONS.get(numeric_form_key(surface)) or NATIVE_COUNTS.get(surface)
        if allowed and result.get(span) not in allowed:
            if len(allowed) == 1:
                result[span] = allowed[0]
            else:
                result.pop(span, None)
        elif span in numeric_suffixes:
            candidates = lookup(surface)
            compatible = [kana for kana in candidates if numeric_suffixes[span].endswith(kana)]
            if len(compatible) == 1:
                result[span] = compatible[0]
            elif len(candidates) == 1:
                result[span] = candidates[0]
    if tuned:
        # Splitting a larger raw token can leave no whole-token baseline.
        # Recover unambiguous entries, except deliberately ambiguous dates.
        for a, b, word in units:
            if ((a, b) not in result and word not in {"一昨日", "一昨年"}
                    and re.fullmatch("[一-龥々ぁ-ん]+", word) and not word.isnumeric()
                    and reading_target(word) and len(candidates := lookup(word)) == 1):
                result[a, b] = candidates[0]
        result.update(tuned_defaults(units, result))
        result.update(classifier_defaults(text, units, result))
    # An estimated spelling is not evidence against a known dictionary reading.
    if spell_unknown:
        for a, b, word in units:
            if (a, b) not in result and (fallback := alphabet_fallback(word)):
                result[a, b] = fallback
    return result


def local_reading_row(text, prepared, readings):
    """Run the final numeric rules independently, using only the local readings."""
    # Saved Sudachi baselines don't include the full annotation metadata.
    source = {"kaomoji_spans": (), "kanji_digit_runs": (), **prepared, "text": text}
    _, units = reading_view(source, source["units"])
    for unit in units:
        if "number" in unit:
            unit["reading"] = (unit.get("fixed_reading") or unit["reading"]
                               or readings.get(tuple(unit["span"])))
    row = dict(text=text, number=0, units=units)
    replacements = finalize_numeric_units(row)
    return row, replacements


def clear_numeric_boundary_changes(text, units, prepared, readings, names=()):
    """Accept a local numeric rewrite only if the entire output matches, kana included."""
    local, replacements = local_reading_row(text, prepared, readings)
    return clear_matching_boundaries(units, local, replacements, names)


def clear_matching_boundaries(units, local, replacements, names):
    changed = 0
    for start, end in replacements:
        if any(a < end and start < b for a, b in names):
            continue
        expected = [(a, b, unit["reading"]) for unit in local["units"]
                    for a, b in [unit["span"]] if start <= a and b <= end]
        parts = [u for u in units if start <= u["start"] and u["end"] <= end]
        if [(u["start"], u["end"], u["reading"]) for u in parts] != expected:
            continue
        for part in parts:
            if "Boundary correction" in part["changes"]:
                part["changes"].remove("Boundary correction")
                changed += 1
    return changed


def refresh_comparison_baseline(doc, tokenizer, lookup, name_ranges=None):
    """Remove only superseded comparison cues from older bulk drafts and restores."""
    if doc["state"] != "bulk" or doc.get("skipped"):
        return 0
    changed = 0
    comparison = {"Boundary correction", SUDACHI_READING_CHANGE}
    for row in doc["sentences"]:
        line = row.get("restorable") or row
        units = line.get("units", ())
        if line["status"] != "draft" or not any(comparison.intersection(u["changes"]) for u in units):
            continue
        text = row["text"]
        tokens = tokenizer.tokenize(text, SplitMode.B)
        prepared = prepare_annotation(text, lambda _: tokens)
        previous = prepare_annotation(text, lambda _: tokens, tuned=False)
        previous["sudachi_meta"] = prepared["sudachi_meta"] = sudachi_baseline_metadata(text, tokens, tokenizer)
        readings = prepared_readings(prepared, lookup, spell_unknown=False)
        original = prepared_readings(previous, lookup, spell_unknown=False, tuned=False)
        names = [note["span"] for note in line.get("known_names", ())]
        if name_ranges:
            names.extend(span[:2] for span in name_ranges.get(str(row["number"]), ()))
        local, replacements = local_reading_row(text, prepared, readings)
        # A new split or join must match over the entire original span. A
        # partial agreement must not mask a different edit on its other side.
        old_cuts = {0, *(b for _, b, _ in previous["units"])}
        new_cuts = {0, *(b for _, b, _ in prepared["units"])}
        moved = old_cuts ^ new_cuts
        if moved:
            replacements.extend((a, b) for a, b in pairwise(sorted(old_cuts & new_cuts))
                                if any(a < cut < b for cut in moved))
        changed += clear_matching_boundaries(units, local, replacements, names)
        for u in units:
            span = start, end = u["start"], u["end"]
            if (SUDACHI_READING_CHANGE in u["changes"] and u["target"] and u["reading"]
                    and original.get(span) != u["reading"] == readings.get(span)
                    and not any(a < end and start < b for a, b in names)):
                u["changes"].remove(SUDACHI_READING_CHANGE)
                changed += 1
    return changed


def prepared_join_readings(baseline, readings):
    """Return readings for prepared units spanning more than one whole Sudachi token."""
    raw = baseline.get("sudachi_b", ())
    first_ends = {start: end for start, end, _ in raw}
    raw_ends = {end for _, end, _ in raw}
    return {(start, end): readings[start, end] for start, end, _ in baseline["units"]
            if start in first_ends and first_ends[start] < end and end in raw_ends
            and (start, end) in readings}


def accepted_voicing_change(unit, before, after):
    decision = unit.get("rendaku", {})
    return ((not decision.get("counter") or decision.get("source") in {"compound_cache", "request_cache"})
            and decision.get("reading") == after
            and bool(initial_alternatives(before, (after,))))


def reading_split_suggestions(surface, reading, lookup, dictionary):
    """Cover every supported cut with complete, exact dictionary paths."""
    if not reading or len(surface) < 2 or not READING_KANA.fullmatch(reading) or reading in lookup(surface):
        return []
    # One longest prefix and suffix per (surface, reading) offset suffice to
    # witness each boundary, even when different cuts are mutually exclusive.
    prefixes = [{0: ()}] + [{} for _ in surface]
    edges = defaultdict(list)
    for i in range(len(surface)):
        if not prefixes[i]:
            continue
        for j in range(i + 1, len(surface) + 1):
            word = surface[i:j]
            for kana in lookup(word):
                for k, prefix in prefixes[i].items():
                    if not kana or not reading.startswith(kana, k):
                        continue
                    if not (alignments(word, kana) if reading_target(word) else kana_view(word) == kana):
                        continue
                    end = k + len(kana)
                    part = (word, kana)
                    edges[i, k].append((part, j, end))
                    if len(prefix) + 1 > len(prefixes[j].get(end, ())):
                        prefixes[j][end] = prefix + (part,)
    if len(reading) not in prefixes[-1]:
        return []
    suffixes = {(len(surface), len(reading)): ()}
    paths = []
    for i in range(len(surface) - 1, 0, -1):
        for k, prefix in prefixes[i].items():
            tails = [(part,) + suffixes[j, end] for part, j, end in edges[i, k] if (j, end) in suffixes]
            if tails:
                suffixes[i, k] = max(tails, key=len)
                paths.append(prefix + suffixes[i, k])

    covered, suggestions = set(), []
    for path in sorted(paths, key=len, reverse=True):
        cuts, offset = set(), 0
        for word, _ in path[:-1]:
            offset += len(word)
            cuts.add(offset)
        if cuts <= covered:
            continue
        evidence = collect_dictionary_evidence([word for word, _ in path], dictionary)
        parts = []
        for word, kana in path:
            ruby = project(word, kana, evidence)[1]
            choices = []
            if ruby:
                for option in ranked(lookup(word), kana, Counter()):
                    if bases := project(word, option, evidence)[1]:
                        choices.append(dict(reading=option, ruby=bases))
            parts.append(dict(surface=word, reading=kana, ruby=ruby, choices=choices))
        suggestions.append(dict(kind="dictionary_decomposition", units=parts))
        covered.update(cuts)
    return suggestions


def processed_name_spans(drafts):
    """Include all identified names, even when the search returned no reading."""
    rows = indexed(drafts)
    spans = defaultdict(set)
    for receipt in drafts.get("name_readings", ()):
        for line in receipt["numbers"]:
            number = int(line)
            if text := rows.get(number, {}).get("text"):
                spans[number].update(span for _, _, span, _ in
                                     name_parts(text, receipt["names"], line, include_unread=True))
    return spans


def decomposition_exclusion(unit, names, joins):
    start, end = unit["start"], unit["end"]
    if any(a <= start and end <= b for a, b in names):
        return "name"
    if unit.get("reading") and joins.get((start, end, unit["surface"])) == unit["reading"]:
        return "join"
    return None


def suggestion_cuts(options):
    cuts = set()
    for option in options:
        offset = 0
        for part in option["units"][:-1]:
            offset += len(part["surface"])
            cuts.add(offset)
    return cuts


def add_dictionary_decompositions(doc, suggest, names, joins):
    """Preserve existing choice indices and specialized review controls."""
    added = 0
    for row in doc["sentences"]:
        for unit in row.get("restorable", row).get("units", ()):
            options = unit.get("split_suggestions", [])
            if (not unit.get("target") or unit.get("provisional_b")
                    or any(option.get("kind") for option in options)
                    or decomposition_exclusion(unit, names.get(row["number"], ()), joins.get(row["number"], {}))):
                continue
            covered = suggestion_cuts(options)
            for option in suggest(unit["surface"], unit.get("reading")):
                cuts = suggestion_cuts([option])
                if cuts - covered:
                    unit.setdefault("split_suggestions", []).append(option)
                    covered.update(cuts)
                    added += 1
    return added


def add_range_readings(doc, surface, lookup, *, limit=12):
    words = doc.setdefault("split_readings", {})
    changed = False
    for start in range(len(surface)):
        for end in range(start + 1, min(len(surface), start + limit) + 1):
            part = surface[start:end]
            if part not in words and part.strip() and not ARABIC_DIGITS.fullmatch(part) and (readings := lookup(part)):
                words[part] = list(readings)
                changed = True
    return changed


def allocate_prepared_split(units, baseline, reading, dictionary, lookup):
    """Prefer the original readings, then try dictionary and voicing alternatives."""
    evidence = collect_dictionary_evidence({part for _, _, part in units}, dictionary)
    readings = []
    for start, end, part in units:
        if not reading_target(part):
            kana = kana_view(part)
            readings.append({kana: dict(surface=part, reading=kana, ruby=[], choices=[])}
                            if READING_KANA.fullmatch(kana) and kana.strip("ー〜") else {})
            continue
        known = ranked((*lookup(part), *inflected_review_readings(part, lookup)),
                       baseline.get((start, end)), Counter())
        choices = {kana: bases for kana in known if (bases := project(part, kana, evidence)[1])}
        alternatives = [dict(reading=kana, ruby=bases) for kana, bases in choices.items()]
        for kana in known if start != units[0][0] else ():
            for first in sorted(VOICING_ALTERNATIVES.get(kana[0], ())):
                variant = first + kana[1:]
                if variant not in choices and (bases := project(part, variant, evidence)[1]):
                    choices[variant] = bases
        readings.append({kana: dict(surface=part, reading=kana, ruby=bases,
                                     choices=[dict(reading=kana, ruby=bases),
                                              *(item for item in alternatives if item["reading"] != kana)])
                         for kana, bases in choices.items()})

    @cache
    def match(i, offset):
        if i == len(readings):
            return () if offset == len(reading) else None
        for kana, part in readings[i].items():
            if reading.startswith(kana, offset) and (tail := match(i + 1, offset + len(kana))) is not None:
                return (part, *tail)
        return None

    return match(0, 0)


def add_loop_choices(annotation, readings, dictionary, lookup):
    """Expose reversible API disagreements only when the current ruby can be preserved."""
    for loop in annotation.get("tentative_boundary", {}).get("loops", ()):
        if not (words := loop.get("alternative")) or any(
                option["span"] == loop["span"] for option in annotation.get("learned_boundaries", ())):
            continue
        a, b = loop["span"]
        current = [u for u in annotation["units"] if a <= u["start"] and u["end"] <= b]
        if (not current or current[0]["start"] != a or current[-1]["end"] != b
                or any(not u.get("reading") or u.get("provisional_b") for u in current)
                or [u["surface"] for u in current] == words
                or "".join(u["surface"] for u in current) != "".join(words)):
            continue
        reading = "".join(u["reading"] for u in current)
        parts = []
        for word in words:
            parts.append((a, a + len(word), word))
            a += len(word)
        layout = allocate_prepared_split(parts, {**readings, (parts[0][0], b): reading}, reading, dictionary, lookup)
        if layout:
            annotation.setdefault("learned_boundaries", []).append(
                dict(span=loop["span"], alternatives=[list(layout)], contextual=True, loop=True))


def add_api_merge_splits(doc, drafts, dictionary, lookup, name_spans):
    """Offer the exact prepared boundaries of a merged API span, without retokenizing."""
    added = 0
    for row in doc["sentences"]:
        draft = drafts.get(row["number"], {})
        baseline = draft.get("sudachi_baseline")
        if not baseline or not draft.get("boundary_corrected") or draft["text"] != row["text"]:
            continue
        annotation = row.get("restorable", row)
        candidates = {tuple(entry["span"]) for entry in annotation.get("dictionary", ())
                      if entry["kind"] in {"candidate", "proposed"}}
        names = name_spans.get(row["number"], ())
        api_spans = {tuple(u["span"]) for u in draft.get("units", ())}
        readings = prepared_readings(baseline, lookup)
        add_loop_choices(annotation, readings, dictionary, lookup)
        for unit in annotation.get("units", ()):
            span = start, end = unit["start"], unit["end"]
            reading = unit.get("reading")
            options = unit.get("split_suggestions", ())
            if (span not in api_spans or span in candidates or unit.get("provisional_b")
                    or any(a <= start and end <= b for a, b in names)
                    or "Boundary correction" not in unit.get("changes", ())
                    or any(o.get("kind") not in (None, "dictionary_decomposition") for o in options)
                    or not reading or not READING_KANA.fullmatch(reading)):
                continue
            parts = [(a, b, word) for a, b, word in baseline["units"] if start <= a and b <= end]
            if (len(parts) < 2 or parts[0][0] != start or parts[-1][1] != end
                    or any(x[1] != y[0] for x, y in zip(parts, parts[1:]))
                    or "".join(word for _, _, word in parts) != unit["surface"]):
                continue
            cuts = {b - start for _, b, _ in parts[:-1]}
            if cuts <= suggestion_cuts(options):
                continue
            if layout := allocate_prepared_split(parts, readings, reading, dictionary, lookup):
                unit.setdefault("split_suggestions", []).append(dict(kind="api_merge", units=layout))
                added += 1
    return added


def dictionary_candidate_splits(dictionary, lookup):
    """Offer the prepared Sudachi B split when its parts support the full reading."""
    tokenizer = dictionary.create()

    @cache
    def suggestion(surface, reading):
        if not reading or not READING_KANA.fullmatch(reading):
            return None
        tokens = tokenizer.tokenize(surface, SplitMode.B)
        prepared = prepare_annotation(surface, lambda _: tokens)
        units = prepared["units"]
        if len(units) < 2:
            return None
        prepared["sudachi_meta"] = sudachi_baseline_metadata(surface, tokens, tokenizer)
        baseline = prepared_readings(prepared, lookup)
        parts = allocate_prepared_split(units, baseline, reading, dictionary, lookup)
        return dict(kind="dictionary_candidate", units=parts) if parts else None

    def refresh(doc):
        if doc["state"] != "bulk" or doc.get("skipped"):
            return 0
        added = 0
        for row in doc["sentences"]:
            annotation = row.get("restorable", row)
            targets = {(tuple(entry["span"]), entry["surface"], entry["reading"])
                       for entry in annotation.get("dictionary", ()) if entry["kind"] in {"candidate", "proposed"}}
            for unit in annotation.get("units", ()) if targets else ():
                key = (unit["start"], unit["end"]), unit["surface"], unit["reading"]
                if key not in targets or unit.get("provisional_b"):
                    continue
                changed = add_range_readings(doc, unit["surface"], lookup, limit=16)
                if (any(item.get("kind") == "document_candidate"
                                              for item in unit.get("split_suggestions", ()))
                        or not (option := suggestion(unit["surface"], unit["reading"]))):
                    added += changed
                    continue
                signature = [(part["surface"], part["reading"]) for part in option["units"]]
                options = unit.setdefault("split_suggestions", [])
                if not any([(part["surface"], part["reading"]) for part in item["units"]] == signature
                           for item in options):
                    options.append(option)
                    changed = True
                added += changed
        return added

    return refresh


def registration_proposals(report):
    proposals = defaultdict(dict)
    for candidate in report["candidates"].values():
        status = candidate["status"]
        if report.get("voting") == "document":
            if status not in {"proposed", "skip", "pos_review"}:
                continue
            answer = candidate["answer"]
            decision = dict(reason=answer["reason"], label=answer["pos"])
            if status == "skip":
                decision["register"] = False
            if status == "proposed" or (status == "skip" and candidate.get("sudachi_pos")):
                # Older receipts may contain a model-supplied translation or alias.
                pos = candidate["sudachi_pos"]
                if pos[-1] == "終止形-一般":
                    decision["proposal"] = dict(lemma=answer["lemma"], reading=answer["reading"], pos=pos)
                else:
                    decision["proposal"] = dict(lemma=candidate["surface"], reading=candidate["reading"], pos=pos)
            for item in candidate["evidence"]:
                key = tuple(item["span"]), candidate["surface"], candidate["reading"]
                badge = dict(kind="candidate", span=item["span"], surface=candidate["surface"],
                             reading=candidate["reading"], decision=decision)
                if addition := candidate.get("reading_addition"):
                    badge["reading_addition"] = addition
                proposals[item["number"]][key] = badge
            continue
        if status != "proposed":
            continue
        answer = candidate["answer"]
        for item in candidate["evidence"]:
            key = tuple(item["span"]), candidate["surface"], candidate["reading"]
            proposals[item["number"]][key] = dict(kind="proposed", span=item["span"],
                                                 surface=candidate["surface"], lemma=answer["lemma"],
                                                 reading=answer["reading"])
    return proposals


def refresh_document_candidate_joins(doc, *, linked_only=False):
    """Give matching occurrences in a bulk document the same reversible candidate."""
    if doc["state"] != "bulk" or doc.get("skipped"):
        return 0
    rows = [row for row in doc["sentences"] if row["status"] == "draft"]
    # Restrict propagation through name/search annotations to a group that
    # actually supplied this proposal. A matching substring alone is insufficient.
    linked = {}
    for group in doc.get("repeated_expressions", ()):
        members = {tuple(place) for place in group["occurrences"]}
        for place in members:
            linked[place] = members
    sources = defaultdict(set)
    candidates = {}
    for row in rows:
        for badge in row.get("dictionary", ()):
            if badge["kind"] != "candidate" or badge.get("reading_addition"):
                continue
            key = badge["surface"], badge["reading"]
            sources[key].add((row["number"], *badge["span"]))
            previous = candidates.setdefault(key, badge)
            if previous and previous["decision"].get("proposal") != badge["decision"].get("proposal"):
                candidates[key] = None
    candidates = sorted((badge for badge in candidates.values()
                         if badge and badge["decision"].get("proposal") and badge["reading"]),
                        key=lambda badge: (-len(badge["surface"]), badge["surface"], badge["reading"]))
    merged = 0
    for row in rows if candidates else ():
        units = row.get("units", [])
        if not units or row.get("detail"):
            continue
        badges = list(row.get("dictionary", ()))
        for badge in candidates:
            surface, reading = badge["surface"], badge["reading"]
            if surface not in row["text"]:
                continue
            ends = {unit["end"]: i for i, unit in enumerate(units)}
            for i in range(len(units) - 1, -1, -1):
                start = units[i]["start"]
                end = start + len(surface)
                j = ends.get(end, -1)
                if j < i or not row["text"].startswith(surface, start):
                    continue
                members = linked.get((row["number"], start, end))
                shared = members and not members.isdisjoint(sources[surface, reading])
                if not shared and (linked_only or i == j):
                    continue
                parts = units[i:j + 1]
                if (parts[-1]["end"] != end or any(part["reading"] is None for part in parts)
                        or "".join(part["reading"] for part in parts) != reading
                        or any(a < end and start < b for a, b in (item["span"] for item in badges))
                        or any(start < join["cut"] < end for join in row.get("dictionary_joins", ()))):
                    continue
                if i == j:
                    badges.append(dict(badge, span=[start, end]))
                    merged += 1
                    continue
                notes = [item for items in (row.get("known_names", ()), row.get("search_evidence", ()))
                         for item in items if item["span"][0] < end and start < item["span"][1]]
                if (any(part["review"] or part.get("split_suggestions") or part.get("provisional_b")
                        or (part.get("web_evidence") and not shared) for part in parts)
                        or any(not shared or note["span"] != [start, end] for note in notes)):
                    continue
                for part in parts:
                    if evidence := part.get("web_evidence"):
                        row.setdefault("search_evidence", []).append(dict(
                            evidence, span=[part["start"], part["end"]],
                            match_span=[start, end], match_reading=reading))
                ruby = [[a + part["start"] - start, b + part["start"] - start, kana]
                        for part in parts for a, b, kana in part["ruby"]]
                target = any(part["target"] for part in parts)
                changes = list(dict.fromkeys(change for part in parts for change in part["changes"]))
                if "Boundary correction" not in changes:
                    changes.append("Boundary correction")
                units[i:j + 1] = [dict(start=start, end=end, surface=surface, reading=reading,
                                       target=target, ruby=ruby, changes=changes, review=[],
                                       choices=[dict(reading=reading, ruby=ruby)] if target else [],
                                       split_suggestions=[dict(kind="document_candidate", units=parts)])]
                if row.get("known_names"):
                    set_known_name_notes(row, row["known_names"])
                badges.append(dict(badge, span=[start, end]))
                merged += 1
        if badges:
            row["dictionary"] = sorted(badges, key=lambda item: (tuple(item["span"]), item["kind"]))
    return merged


def dictionary_boundary_matches(report):
    matches = defaultdict(set)
    for candidate in report["candidates"].values():
        if candidate["status"] == "existing_surface":
            for item in candidate["evidence"]:
                if item["boundary_change"]:
                    matches[item["number"]].add((*item["span"], candidate["surface"], candidate["reading"]))
    return matches


def add_dictionary_boundary_matches(row, matches):
    badges = [dict(kind="boundary_match", span=[u["start"], u["end"]], surface=u["surface"], reading=u["reading"])
              for u in row.get("units", ()) if "Boundary correction" in u["changes"]
              and (u["start"], u["end"], u["surface"], u["reading"]) in matches]
    if not badges:
        return False
    existing = row.setdefault("dictionary", [])
    new = [badge for badge in badges if badge not in existing]
    if not new:
        return False
    existing.extend(new)
    existing.sort(key=lambda item: (tuple(item["span"]), item["kind"]))
    return True


def refresh_dictionary_boundary_matches(doc, matches):
    changed = False
    for row in doc["sentences"]:
        if candidates := matches.get(row["number"]):
            for annotation in (row, row.get("restorable", {})):
                changed |= add_dictionary_boundary_matches(annotation, candidates)
    return changed


def copy_review_app(destination):
    """Keep review controls in sync with the annotation format being published."""
    for name in ("index.html", "style.css", "review.js", "review-sessions.js", "syntax.js"):
        copyfile(APP / name, destination / name)


def build(reviewed, drafts, source, numbering, destination, *, dictionary_candidates=None):
    rows, initial = indexed(reviewed), indexed(drafts)
    source_rows = indexed(source)
    numbers = [n for doc in numbering for n in doc["sentences"]]
    document_numbers = [doc["number"] for doc in numbering]
    if (len(numbers) != len(set(numbers)) or set(numbers) != rows.keys()
            or len(set(document_numbers)) != len(document_numbers)
            or any(type(n) is not int or n < 1 for n in document_numbers)):
        raise ValueError("Numbering must cover each sentence exactly once with unique document numbers")
    dictionary = annotation_dictionary()
    lexicon = json.loads(REVIEWED.read_bytes())
    refresh_dictionary_readings = dictionary_reading_annotations(dictionary, blocked=disabled_pairs(lexicon))
    review_registrations = reviewed_dictionary_forms(lexicon)
    inflections = {(width_key(form["surface"]).lower(), form["reading"]) for form in lexicon
                   if form.get("sudachi", {}).get("dictionary_form") and not form.get("disabled")}
    lookup = cache(lambda surface: dictionary_readings(surface, dictionary))
    is_counter = counter_lookup(dictionary)
    split_suggestions = cache(lambda surface, reading: reading_split_suggestions(surface, reading, lookup, dictionary))
    refresh_candidate_splits = dictionary_candidate_splits(dictionary, lookup)
    all_units = [u for row in rows.values() if row["status"] == "draft" for u in row["units"]]
    restore_units = [u for row in rows.values() for u in row.get("restorable", {}).get("row", {}).get("units", ())]
    evidence = collect_dictionary_evidence(
        {u["surface"] for u in chain(all_units, restore_units)
         if "number" in u or u.get("method") in PROJECTED_LOCAL_READINGS}, dictionary)
    ruby_dictionary = load_ruby_dictionary()
    history = Counter((u["surface"], u["reading"]) for u in all_units
                      if u["reading"] and u.get("review_correction"))
    proposals = registration_proposals(dictionary_candidates) if dictionary_candidates is not None else {}
    boundary_matches = dictionary_boundary_matches(dictionary_candidates) if dictionary_candidates is not None else {}
    search_evidence = web_evidence_index(reviewed)
    span_evidence = span_evidence_index(reviewed)
    unconfirmed_searches = {}
    known_names = known_name_notes(drafts)
    name_spans = processed_name_spans(drafts)
    unverified_names = unverified_name_occurrences(drafts)
    unverified_searches = {}
    name_search_ranges = {}

    @cache
    def projection(surface, reading):
        return project(surface, reading, evidence, ruby_dictionary=ruby_dictionary)[1]

    index, published_proposals, visible_sources = [], set(), set()
    arabic_reviews = {}
    kanji_seen = {}
    provisional_seen, decisions = set(), b_decisions()
    destination.mkdir(mode=0o700, parents=True, exist_ok=False)
    (destination / "documents").mkdir()
    for doc in numbering:
        lines, split_readings, joins, draft_rows = [], {}, {}, {}
        for number in doc["sentences"]:
            row = rows[number]
            if row["status"] == "excluded":
                lines.append(dict(number=number, status="excluded", pre_screened=True))
                continue
            if row["status"] not in VISIBLE or source_rows[number]["status"] != "ready_for_reading":
                continue
            text = row["text"]
            if text != source_rows[number]["text"]:
                raise ValueError(f"Unmatched source for sentence {number}")
            line = dict(number=number, text=text, status=row["status"])
            if row["status"] == "skip_source" and isinstance(reason := row.get("reason"), dict):
                note = ("語の途中に空白があるため。" if reason.get("kind") == "space_inside_word"
                        else reason.get("reason"))
                if isinstance(note, str) and note.strip():
                    line["source_skip_note"] = note.strip()
            visible_sources.add((doc["number"], number))
            if row.get("unskipped"):
                line["unskipped"] = True
            lines.append(line)
            original_draft = None
            if row["status"].startswith("skip_") and (restore := row.get("restorable")):
                row, original_draft = restore["row"], restore["draft"]
                if (row["status"] not in {"draft", "boundary_review"} or row["text"] != text
                        or original_draft["text"] != text or row["number"] != number
                        or original_draft["number"] != number):
                    raise ValueError(f"Invalid restorable annotation for sentence {number}")
                line["restorable"] = {"status": row["status"]}
                line = line["restorable"]
            if tentative := row.get("tentative_boundary"):
                line["status"] = "boundary_review"
                line["tentative_boundary"] = {**tentative, "units": checked_units(text, tentative["units"])}
            if row["status"] != "draft":
                continue
            if choices := row.get("dictionary_joins"):
                line["dictionary_joins"] = choices
            if original_draft is None:
                original_draft = initial[number]
            draft_rows[number] = original_draft
            baseline = original_draft.get("sudachi_baseline", source_rows[number])
            prepared = {(a, b) for a, b, _ in checked_units(text, baseline["units"])}
            quiet = quiet_connective_spans(text, prepared, {tuple(u["span"]) for u in row["units"]})
            baseline_readings = prepared_readings(baseline, lookup, spell_unknown=False)
            joined_readings = prepared_join_readings(baseline, baseline_readings)
            joins[number] = {(a, b, word): joined_readings[a, b] for a, b, word in baseline["units"]
                             if (a, b) in joined_readings}
            provisional = {(a, b, surface, kana) for (a, b, surface), meta in
                           zip(baseline.get("sudachi_b", ()), baseline.get("sudachi_meta", ()))
                           if (kana := katakana(meta["reading"])) and provisional_b_parts(surface, kana)
                           and b_key(surface, kana) not in decisions}
            draft_units = {tuple(u["span"]): u for u in original_draft["units"]}
            draft = {span: u["reading"] for span, u in draft_units.items()}
            units, line["units"] = row["units"], []
            checked_units(text, [(*u["span"], u["surface"]) for u in units])
            registrations = registered_usage_badges(baseline, units, review_registrations, inflections)
            for unit in units:
                key = tuple(unit["span"]), unit["surface"], unit["reading"]
                if proposal := proposals.get(number, {}).get(key):
                    registrations.append(proposal)
                    if proposal["kind"] == "proposed":
                        published_proposals.add(proposal_key(proposal))
            if registrations:
                line["dictionary"] = sorted(registrations, key=lambda item: (tuple(item["span"]), item["kind"]))
            for unit in units:
                if unit.get("one_day_duration"):
                    start, end = unit["span"]
                    whole, digit, day = (start - 1, end), (start - 1, start), (start, end)
                    if whole in prepared:
                        prepared.remove(whole)
                        prepared.update((digit, day))
                        baseline_readings[day] = "ニチ"
                    if whole in draft:
                        draft[day] = "ニチ" if draft[whole] == "イチニチ" else draft[whole]
            for unit in units:
                start, end = unit["span"]
                span = start, end
                surface, reading = unit["surface"], unit["reading"]
                optional = unit.get("allow_no_reading", False)
                target = (optional or "number" in unit or unit.get("method") == "weekday_list"
                          or unit.get("method") in PROJECTED_LOCAL_READINGS)
                ruby = [(a-start, b-start, item["reading"]) for item in row["ruby"]
                        for a, b in [item["span"]] if start <= a < b <= end]
                changes = []
                if (span not in prepared and span not in quiet) or unit.get("name_boundary_split"):
                    changes.append("Boundary correction")
                baseline_reading = baseline_readings.get(span, reading)
                # The dedicated 等 tie-breaker completes the API answer. Compare
                # that answer to Sudachi and still flag any later reading edit.
                draft_reading = unit.get("nado_review_reading", draft.get(span, reading))
                context_reading = unit.get("context_reading")
                use_context_baseline = context_reading == reading and context_reading is not None
                if use_context_baseline:
                    baseline_reading = draft_reading = reading
                if (target and reading and baseline_reading != reading
                        and not accepted_voicing_change(unit, baseline_reading, reading)):
                    changes.append(SUDACHI_READING_CHANGE)
                if (draft_reading != reading and not resolved_reading_format_failure(draft_units.get(span, {}), unit)
                        and not accepted_voicing_change(unit, draft_reading, reading)):
                    changes.append("Reading review")
                if unit.get("rendaku", {}).get("source") == "unresolved":
                    changes.append("漢数字と助数詞の読みが未確定")
                elif unit.get("rendaku", {}).get("source") == "fresh":
                    changes.append("Counter checked by Astra" if unit["rendaku"].get("counter")
                                   else "Rendaku checked by Astra")
                reading_choices = []
                if target:
                    candidates = {alt["reading"] for alt in unit.get("reading_alternatives", ())}
                    candidates.update((optional and optional_reading_choices(surface)) or lookup(surface))
                    if joined_reading := joined_readings.get(span):
                        candidates.add(joined_reading)
                    frequencies = {kana: history[surface, kana] for kana in candidates}
                    for kana in ranked(candidates, reading, Counter(frequencies)):
                        bases = ruby if kana == reading and ruby else projection(surface, kana)
                        if bases or kana == reading:
                            reading_choices.append(dict(reading=kana, ruby=bases))
                    if optional:
                        reading_choices.append(dict(reading=None, ruby=[]))
                    if 1 < len(surface) <= 16:
                        for cut in range(1, len(surface)):
                            for part in (surface[:cut], surface[cut:]):
                                if part not in split_readings and not ARABIC_DIGITS.fullmatch(part) and (known := lookup(part)):
                                    split_readings[part] = list(known)
                line["units"].append(dict(start=start, end=end, surface=surface, reading=reading,
                                          target=target, ruby=ruby, choices=reading_choices,
                                          changes=changes, review=unit.get("review", [])))
                if unit.get("repeated_reading") and "repeated_boundary_alignment" in unit.get("review", ()):
                    line["units"][-1]["repeated_reading"] = unit["repeated_reading"]
                if unit.get("linking_no"):
                    line["units"][-1]["linking_no"] = True
                if (unit.get("rendaku_separate") or (surface in COMPOUND_VOICING_EXEMPT
                        and not unit.get("rendaku", {}).get("counter"))):
                    line["units"][-1]["rendaku_separate"] = True
                decision = unit.get("rendaku", {})
                if decision.get("counter") and decision.get("source") == "human_override":
                    line["units"][-1]["kanji_counter_human"] = True
                if ((key := decision.get("override_key"))
                        and (decision.get("reading") == reading or decision.get("source") == "human_conflict")):
                    line["units"][-1]["rendaku_override_key"] = key
                if reading and unit.get("blind_confirmation") == reading:
                    line["units"][-1]["blind_confirmation"] = reading
                if use_context_baseline:
                    line["units"][-1]["context_reading"] = context_reading
                if (start, end, surface, reading) in provisional:
                    line["units"][-1]["provisional_b"] = True
                elif not target and (suggestions := kana_boundary_suggestions(
                        surface, reading, required=unit.get("kana_boundary_unsure", False))):
                    line["units"][-1]["split_suggestions"] = suggestions
                if target and not unit.get("review"):
                    note = search_evidence.get((number, span, surface, reading))
                    if not note and (name_evidence := unit.get("name_evidence")) and "span" not in name_evidence:
                        note = confirmed_search_evidence({**name_evidence, "reading": reading}, reading)
                    if note:
                        line["units"][-1]["web_evidence"] = note
            if any("Boundary correction" in u["changes"] for u in line["units"]):
                clear_numeric_boundary_changes(text, line["units"], baseline, baseline_readings,
                                               name_spans.get(number, ()))
            strip_standalone_zero_ruby(line)
            split_existing_weekend_day_lists(line)
            if matches := boundary_matches.get(number):
                add_dictionary_boundary_matches(line, matches)
            if names := known_names.get(number):
                set_known_name_notes(line, names)
        if not lines and not any(rows[number]["status"] == FILTERED_HTML_ENTITY for number in doc["sentences"]):
            continue
        count = sum(line["status"] != "excluded" for line in lines)
        public = dict(number=doc["number"], state="bulk" if count else "excluded",
                      sentences=lines if count else [], split_readings=split_readings)
        if not count:
            public["pre_screened"] = True
        elif reason := next((rows[n]["word_salad_reason"] for n in doc["sentences"]
                             if rows[n].get("word_salad_reason")), None):
            public.update(skipped=True, word_salad_reason=reason)
        receipt = dict(rows=[rows[line["number"]] for line in lines])
        mark_first_kanji_counter_reviews(public, kanji_seen, receipt)
        mark_arabic_counters(public, arabic_reviews, receipt)
        refresh_provisional_b(public, provisional_seen, decisions)
        refresh_dictionary_readings(public)
        refresh_candidate_splits(public)
        refresh_missing_kana_number_splits(public)
        refresh_review_reading_choices(public, lookup)
        if span_evidence:
            restore_confirmed_reading_searches(public, reviewed, grouped=span_evidence)
        if groups := repeated_expression_groups(public, reviewed.get("repeated_expressions", {}).get(str(doc["number"]), ())):
            public["repeated_expressions"] = groups
            if refresh_document_candidate_joins(public, linked_only=True):
                refresh_candidate_splits(public)
                refresh_review_reading_choices(public, lookup)
        refresh_contextual_boundary_choices(public, lookup, is_counter)
        add_dictionary_decompositions(public, split_suggestions, name_spans, joins)
        add_api_merge_splits(public, draft_rows, dictionary, lookup, name_spans)
        record_unconfirmed_reading_searches(public, reviewed, unconfirmed_searches)
        record_name_search_ranges(public, drafts, name_search_ranges)
        record_unverified_name_searches(public, unverified_names, unverified_searches)
        public["revision"] = sha256(json_bytes(public)).hexdigest()[:20]
        (destination / "documents" / f'{public["number"]}.json').write_bytes(json_bytes(public))
        entry = dict(number=public["number"], display_number=len(index) + 1, state=public["state"],
                     count=count, revision=public["revision"])
        if public.get("skipped"):
            entry["skipped"] = True
        if not count:
            entry["pre_screened"] = True
        index.append(entry)
    copy_review_app(destination)
    (destination / ".nojekyll").touch()
    manifest = dict(documents=index, issue_url=ISSUE_URL, dataset_revision=REVISION, format="ja-yomi-review-v1")
    if arabic_reviews:
        manifest["arabic_counter_reviews"] = arabic_reviews
    if kanji_seen:
        manifest["kanji_counter_review_seen"] = kanji_seen
    manifest["reading_omission_cues"] = reading_omission_cues(destination, manifest, dictionary)
    if unconfirmed_searches:
        manifest["unconfirmed_reading_searches"] = unconfirmed_searches
    if name_search_ranges:
        manifest["name_search_ranges"] = name_search_ranges
    if unverified_searches:
        manifest["unverified_name_searches"] = unverified_searches
    manifest["dictionary_history"] = dictionary_history(
        lexicon, lambda doc, sentence: (doc, sentence) in visible_sources)
    if dictionary_candidates is not None and published_proposals:
        manifest["dictionary_proposals"] = proposal_catalog([dictionary_candidates], published_proposals)
    build_search_index(destination, manifest)
    (destination / "index.json").write_bytes(json_bytes(manifest))
    return dict(documents=len(index), sentences=sum(doc["count"] for doc in index))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("reviewed", "drafts", "source", "numbering", "destination"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--dictionary-candidates", type=Path)
    args = parser.parse_args()
    load = lambda path: json.loads(path.read_bytes())
    print(build(load(args.reviewed), load(args.drafts), load(args.source), load(args.numbering), args.destination,
                dictionary_candidates=load(args.dictionary_candidates) if args.dictionary_candidates else None))


if __name__ == "__main__":
    main()
