"""Compare saved readings with dictionary readings and their written components."""

from collections import Counter, defaultdict
from functools import cache, lru_cache
import json

from sudachipy import SplitMode

from bccwj_ruby import LATIN_LETTER_READINGS, KANA, KANJI, dictionary_readings, katakana, width_key
from yomi_contextual_reading_defaults import SUDACHI_READING_CHANGE, contextual_reading_defaults
from yomi_dictionary_registration import TEMPLATES, latin_registration_key, proposal_key, registered
from yomi_segmentation import regular_verb_matcher, regular_verb_parts


PERSON_POS = ("名詞", "固有名詞", "人名")


def refresh_published_reading_cues(bundle, index, dictionary):
    """Rebuild display cues after publishing new documents or importing a review."""
    index["first_reading_cues"] = first_reading_cues(bundle, index, dictionary)
    index["reading_omission_cues"] = reading_omission_cues(bundle, index, dictionary)
    index["contextual_reading_defaults"] = contextual_reading_defaults(bundle, index)


def has_dictionary_reading(surface, reading, lookup):
    # Sudachi normalizes ASCII case before tokenization. Direct lookup does not.
    letters = width_key(surface)
    forms = (surface, letters, letters.lower()) if letters.isascii() and letters.isalpha() else (surface,)
    return any(reading in lookup(form) for form in dict.fromkeys(forms))


def first_reading_cues(bundle, index, dictionary):
    """Compute display-only cues from the current accepted and pending readings."""
    def readings(states):
        for entry in index["documents"]:
            if entry["state"] not in states:
                continue
            doc = json.loads((bundle / "documents" / f'{entry["number"]}.json').read_bytes())
            if doc.get("skipped"):
                continue
            for row in doc["sentences"]:
                if row["status"] == "excluded" or row["status"].startswith("skip_"):
                    continue
                for unit in row.get("units", ()):
                    if unit.get("target") and unit.get("reading"):
                        yield entry["number"], row, unit

    counts, sources = defaultdict(Counter), defaultdict(set)
    for number, row, unit in readings({"completed"}):
        if row["status"] == "draft" and not unit.get("review"):
            surface = width_key(unit["surface"])
            counts[surface][unit["reading"]] += 1
            sources[surface].add(number)
    frequent = {surface: (hits.total(), len(sources[surface])) for surface, hits in counts.items()
                if len(sources[surface]) >= 10 and hits.total() >= 20}

    lookup = cache(lambda surface: dictionary_readings(surface, dictionary))
    cues = {}
    for number, row, unit in readings({"bulk", "detail"}):
        surface = width_key(unit["surface"])
        reading = unit["reading"]
        if (not unit.get("kanji_counter_review_key") and surface in frequent and reading not in counts[surface]
                and not has_dictionary_reading(unit["surface"], reading, lookup)):
            cues[f'{number}:{row["number"]}:{unit["start"]}'] = frequent[surface]
    return cues


def is_assigned_reading_addition(badge):
    addition = badge.get("reading_addition", {})
    return addition.get("origin") == "assigned" or addition.get("confirmation_required", False)


def reading_omission_cues(bundle, index, dictionary, *, counts=None):
    """Find assigned readings one kana shorter than a reading of the same surface."""
    @cache
    def known(surface):
        return dictionary_readings(surface, dictionary)

    @cache
    def omission_candidates(surface, reading):
        return [kana for kana in known(surface) if len(kana) == len(reading) + 1
                and any(kana[:i] + kana[i + 1:] == reading for i in range(len(kana)))]

    cues = {}
    for entry in index["documents"]:
        if entry["state"] not in {"bulk", "detail"}:
            continue
        number = entry["number"]
        doc = json.loads((bundle / "documents" / f"{number}.json").read_bytes())
        if doc.get("skipped"):
            continue
        for row in doc["sentences"]:
            if row["status"] == "excluded":
                continue
            for unit in (row.get("restorable") or row).get("units", ()):
                reading, surface = unit.get("reading"), unit["surface"]
                if (not unit.get("target") or not reading or not KANA.fullmatch(reading)
                        or unit.get("kanji_counter_review_key")):
                    continue
                alternatives = known(surface)
                if reading in alternatives:
                    continue
                if counts is not None:
                    counts["unseen"] += 1
                    counts["unseen_known_surface"] += bool(alternatives)
                if candidates := omission_candidates(surface, reading):
                    key = f'{number}:{row["number"]}:{unit["start"]}:{unit["end"]}'
                    cues[key] = dict(reading=reading, candidates=candidates)
    return cues


def composes_reading(surface, reading, lookup):
    """Match kana literally and cover the rest with ordinary dictionary parts."""
    @cache
    def match(start, offset):
        if start == len(surface):
            return offset == len(reading)
        for stop in range(start + 1, len(surface) + 1):
            if start == 0 and stop == len(surface):
                break
            part = surface[start:stop]
            visible = katakana(part)
            candidates = (visible,) if KANA.fullmatch(visible) else lookup(part)
            if any(reading.startswith(kana, offset) and match(stop, offset + len(kana))
                   for kana in candidates):
                return True
        return False

    return match(0, 0)


def reading_addition_pos(surface, entries, templates):
    """Only inherit POS from a reusable headword, never from a stem."""
    ordinary = [entry for entry in entries if entry.part_of_speech()[:2] != ("名詞", "固有名詞")]
    pos = next((entry.part_of_speech() for entry in ordinary
                if width_key(entry.dictionary_form()) == width_key(surface)
                and "/".join(entry.part_of_speech()) in templates()), None)
    return ordinary, pos


ALPHABET_REVIEW = "辞書にない英字の読み"


def refresh_alphabet_review(unit, lookup):
    """Flag nonliteral letter runs separately from the analyzer comparison."""
    reading = unit.get("reading")
    if not reading or not unit.get("target"):
        return False
    letters = width_key(unit["surface"])
    if not (letters.isascii() and letters.isalpha()):
        return False
    spelled = "".join(LATIN_LETTER_READINGS[c] for c in letters.upper())
    literal = reading.replace("ジェイ", "ジェー") == spelled
    previous = unit.get("changes", [])
    changes = [reason for reason in previous if reason != ALPHABET_REVIEW]
    if literal or not has_dictionary_reading(unit["surface"], reading, lookup):
        changes = [reason for reason in changes if reason != SUDACHI_READING_CHANGE]
        if not literal:
            changes.append(ALPHABET_REVIEW)
    if changes == previous:
        return False
    unit["changes"] = changes
    return True


def refresh_latin_registration_matches(doc, lookup):
    """Retire stale proposals from batches prepared before Latin variant matching."""
    changed = False
    for row in doc["sentences"]:
        for annotation in (row, row.get("restorable", {})):
            for entry in list(annotation.get("dictionary", ())):
                if (entry["kind"] not in ("candidate", "proposed") or entry.get("approved_proposal")
                        or entry.get("pending_registration")):
                    continue
                surface, reading = entry["surface"], entry["reading"]
                if not any("a" <= c <= "z" for c in latin_registration_key(surface)):
                    continue
                if any(m.reading_form() == reading for m in lookup(surface)) or not registered(lookup, surface, reading):
                    continue
                unit = next((u for u in annotation.get("units", ()) if [u["start"], u["end"]] == entry["span"]
                             and u["surface"] == surface and u["reading"] == reading), None)
                if not unit:
                    continue
                badges = annotation["dictionary"]
                badges.remove(entry)
                match = dict(kind="boundary_match", span=entry["span"], surface=surface, reading=reading)
                if "Boundary correction" in unit["changes"] and match not in badges:
                    badges.append(match)
                if not badges:
                    del annotation["dictionary"]
                changed = True
    return changed


def dictionary_reading_annotations(dictionary, *, blocked=()):
    """Build an annotator shared by bundle creation, issue import and publication."""
    tokenizer = dictionary.create()
    regular_verb = regular_verb_matcher(lambda text: tokenizer.tokenize(text, SplitMode.B))

    @cache
    def entries(surface):
        return tuple(entry for form in dict.fromkeys((surface, width_key(surface))) for entry in dictionary.lookup(form))

    @cache
    def known(surface):
        return dictionary_readings(surface, dictionary)

    @cache
    def ordinary_part(surface):
        return tuple(kana for kana in known(surface) if any(
            entry.part_of_speech()[:2] != ("名詞", "固有名詞") and katakana(entry.reading_form()) == kana
            for entry in entries(surface)))

    @lru_cache(maxsize=32)
    def joined_verbs(text):
        # Keep the actual sentence boundaries. An isolated spelling can have
        # a different analysis, including a verb where the sentence has none.
        return {span: (parts[0].surface(), parts[0].part_of_speech()[5].partition("-")[0],
                       "".join(m.reading_form() for m in parts[1:]))
                for span, parts in regular_verb_parts(text, lambda s: tokenizer.tokenize(s, SplitMode.B))}

    @cache
    def inflected_part(surface, form=None, pos=("動詞", "形容詞")):
        # 向い can be either 連用形-一般 or 連用形-イ音便. Allow both.
        return {katakana(m.reading_form()) for m in entries(surface)
                if m.part_of_speech()[0] in pos and (form is None or m.part_of_speech()[5].partition("-")[0] == form)}

    def inflection_mismatch(text, span, surface, reading):
        if (not 1 < len(surface) <= 16 or not KANJI.search(surface) or not KANA.fullmatch(surface[-1])
                or known(surface) or not (verb := joined_verbs(text).get(span))):
            return None
        stem, form, ending = verb
        # Exclude the prefix 上っ and incompatible forms such as 来（こ）+ た.
        candidates = {kana + ending for kana in inflected_part(stem, form, ("動詞",))}
        if not candidates or reading in candidates:
            return None
        # Accept other valid stems and cuts, e.g. 活かせ｜て vs 活か｜せ｜て.
        if not composes_reading(surface, reading, lambda w: inflected_part(w, form if w == stem else None)):
            return sorted(candidates)

    @cache
    def templates():
        return json.loads(TEMPLATES.read_bytes())["templates"]

    @cache
    def inspect(surface, reading, role=None):
        known_readings = known(surface) if 0 < len(surface) <= 16 and KANJI.search(surface) else ()
        if not known_readings or reading in known_readings or registered(dictionary.lookup, surface, reading):
            return None
        if role:
            positions = {entry.part_of_speech() for entry in entries(surface)
                         if entry.part_of_speech()[:3] == PERSON_POS
                         and width_key(entry.dictionary_form()) == width_key(surface)}
            for kind in (("一般", "姓", "名") if role == "単独" else (role, "一般")):
                pos = (*PERSON_POS, kind, "*", "*")
                if pos in positions:
                    return known_readings, True, pos
            return None
        ordinary, pos = reading_addition_pos(surface, entries(surface), templates)
        if not ordinary:
            return None
        return known_readings, composes_reading(surface, reading, ordinary_part), pos

    def refresh(doc):
        changed = False
        for row in doc["sentences"]:
            for annotation in (row, row.get("restorable", {})):
                existing = annotation.get("dictionary", [])
                badges = [badge for badge in existing if not (
                    badge["kind"] == "candidate" and is_assigned_reading_addition(badge)
                    and not badge.get("approved_proposal"))]
                evidence = {(tuple(badge["span"]), badge["surface"], badge["reading"])
                            for badge in badges if badge["kind"] == "registered"
                            or badge.get("reading_addition", {}).get("source")}
                occupied = {(tuple(badge["span"]), badge["surface"], badge["reading"]) for badge in badges}
                known_names = annotation.get("known_names", ())
                # KNOWN can override a dictionary reading without a search.
                # Check whole parts even when their kanji can explain the new reading.
                overrides = {(a, b, kana): prior for name in known_names if not name.get("kind")
                             for a, b, prior in name.get("sudachi_overrides", ())
                             for start, end, kana in name["parts"] if (a, b) == (start, end)}
                name_parts = {}
                for name in known_names:
                    full = row["text"][slice(*name["span"])]
                    for i, part in enumerate(name["parts"]):
                        role = "単独" if len(name["parts"]) == 1 else ("姓" if i == 0 else "名")
                        name_parts[tuple(part)] = full, role
                for unit in annotation.get("units", ()):
                    if doc.get("state") == "bulk" and refresh_alphabet_review(unit, known):
                        changed = True
                    reading, surface = unit.get("reading"), unit["surface"]
                    span = (unit["start"], unit["end"])
                    key = (span, surface, reading)
                    full_name, role = name_parts.get((*span, reading), (None, None))
                    in_known_name = any(a <= span[0] and span[1] <= b for a, b in
                                        (name["span"] for name in known_names))
                    eligible = (reading and unit.get("target") and not unit.get("linking_no")
                                and key not in evidence and not unit.get("kanji_counter_review_key"))
                    inspected = inspect(surface, reading, role) if eligible and (full_name or not in_known_name) else None
                    cue = None
                    if inspected and not regular_verb(row.get("text", surface), span, surface, reading):
                        alternatives, compositional, pos = inspected
                        if not compositional and not unit.get("web_evidence"):
                            cue = list(alternatives)
                        if (doc["state"] == "bulk" and annotation is row and row["status"] == "draft"
                                and not doc.get("skipped") and not unit.get("review") and pos and key not in occupied):
                            proposal = dict(lemma=surface, reading=reading, pos=list(pos))
                            if proposal_key(proposal) not in blocked:
                                label = f"の{role}" if role in ("姓", "名") else ""
                                reason = (f"人名「{full_name}」{label}に付与された、辞書にない読みです。"
                                          if full_name else "既存の表記に付与された別の読みです。")
                                badges.append(dict(kind="candidate", span=list(span), surface=surface, reading=reading,
                                                   decision=dict(proposal=proposal, label=pos[0], reason=reason),
                                                   reading_addition=dict(origin="assigned", existing=[
                                                       dict(reading=kana, pos=list(parts)) for kana, parts in sorted({
                                                           (entry.reading_form(), entry.part_of_speech())
                                                           for entry in entries(surface)
                                                       })])))
                    prior = overrides.get((*span, reading))
                    if (prior and unit.get("target") and not unit.get("web_evidence")
                            and prior in known(surface) and reading not in known(surface)):
                        cue = list(known(surface))
                    verb_cue = None
                    if eligible and not in_known_name and not unit.get("web_evidence"):
                        verb_cue = inflection_mismatch(row.get("text", surface), span, surface, reading)
                    for field, value in (("dictionary_mismatch", cue), ("inflection_mismatch", verb_cue)):
                        if value != unit.get(field):
                            changed = True
                            if value:
                                unit[field] = value
                            else:
                                unit.pop(field, None)
                if badges != existing:
                    changed = True
                    if badges:
                        annotation["dictionary"] = badges
                    else:
                        annotation.pop("dictionary", None)
        return changed

    return refresh
