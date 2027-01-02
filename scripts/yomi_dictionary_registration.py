"""Register reviewed proposals using POS and inflection templates from Sudachi core."""
from functools import cache
from hashlib import sha256
from importlib.metadata import version
import json
import re

from yomi_api_cache import json_bytes
from yomi_lexicon import REVIEWED, reviewed_entries
from yomi_segmentation import verb_ending

TEMPLATES = REVIEWED.with_name("registration-templates.json")
HISTORY_ISSUE = "ja-yomi-dictionary-history-issue-v1"


def registration_groups(rows):
    groups = {}
    for row in rows:
        spec = row.get("sudachi")
        if spec is None:
            continue
        base = spec.get("dictionary_form", (row["surface"], row["reading"]))
        identity = [*base, spec["pos"][:5]]
        key = sha256(json_bytes(identity)).hexdigest()[:24]
        groups.setdefault(key, []).append(row)
    return groups


def registration_base(group):
    return next(row for row in group if "dictionary_form" not in row["sudachi"])


def dictionary_history(rows, visible=None):
    history = []
    for key, group in registration_groups(rows).items():
        base = registration_base(group)
        events = base.get("registration_history", [])
        disabled = bool(base.get("disabled"))
        revision = sha256(json_bytes([disabled, events])).hexdigest()[:20]
        public = []
        for event in events:
            item = {name: event[name] for name in ("action", "date", "issue") if name in event}
            if visible is not None:
                for name in ("sources", "findings"):
                    if name in event:
                        item[name] = [source for source in event[name] if visible(source["document"], source["sentence"])]
            public.append(item)
        history.append(dict(id=key, revision=revision, surface=base["surface"], reading=base["reading"],
                            pos=base["sudachi"]["pos"], disabled=disabled, forms=len(group), events=public))
        if len(group) > 1:
            history[-1]["inflections"] = [[row["surface"], row["reading"]] for row in group if row is not base]
    return history


def history_changes(rows, actions, submission):
    if not isinstance(actions, list) or not 1 <= len(actions) <= 3000:
        raise ValueError("Expected between 1 and 3000 dictionary actions")
    current = {entry["id"]: entry for entry in dictionary_history(rows)}
    groups = registration_groups(rows)
    seen, changes = set(), []
    for action in actions:
        if (not isinstance(action, dict) or action.keys() != {"id", "revision", "disabled"}
                or not isinstance(action["id"], str) or not isinstance(action["revision"], str)
                or type(action["disabled"]) is not bool):
            raise ValueError("Invalid dictionary history action")
        key = action["id"]
        if key not in current or key in seen:
            raise ValueError("Unknown or repeated dictionary entry")
        seen.add(key)
        entry = current[key]
        events = registration_base(groups[key]).get("registration_history", [])
        last = events[-1] if events else {}
        if (last.get("submission") == submission and last.get("previous_revision") == action["revision"]
                and entry["disabled"] == action["disabled"]):
            continue
        if entry["revision"] != action["revision"] or entry["disabled"] == action["disabled"]:
            raise ValueError("A dictionary entry has changed since the issue was prepared")
        changes.append(action)
    return changes


def acknowledge_dictionary_notices(index, keys):
    current = {f"{entry['id']}:{entry['revision']}" for entry in index.get("dictionary_history", ())
               if entry["disabled"] and entry["events"] and entry["events"][-1]["action"] == "rejected"}
    current.update(json_bytes([item["submission"], item["surface"], item["reading"]]).decode()
                   for item in index.get("dictionary_declines", ()))
    acknowledge_dictionary_keys(index, "dictionary_notices_read", keys, current)


def dictionary_history_keys(index):
    return ({f"{entry['id']}:{entry['revision']}" for entry in index.get("dictionary_history", ())}
            | {json_bytes([item["submission"], item["surface"], item["reading"]]).decode()
               for item in index.get("dictionary_declines", ())}
            | {f"pending:{item['submission']}" for item in index.get("dictionary_pending", ())})


def acknowledge_dictionary_history(index, keys):
    acknowledge_dictionary_keys(index, "dictionary_history_read", keys, dictionary_history_keys(index))


def acknowledge_dictionary_keys(index, field, keys, current):
    if (not isinstance(keys, list) or len(keys) > 3000
            or any(not isinstance(key, str) or not key for key in keys)
            or len(keys) != len(set(keys))):
        raise ValueError(f"Invalid {field} acknowledgment")
    if read := current.intersection(keys):
        index[field] = sorted(set(index.get(field, ())) | read)


_LATIN = re.compile("[a-zA-Zａ-ｚＡ-Ｚ]")


def latin_registration_key(surface):
    return _LATIN.sub(lambda m: chr(ord(m[0]) - (0xFEE0 if ord(m[0]) > 127 else 0)).lower(), surface)


@cache
def _reviewed_spellings():
    spellings = {}
    for row in reviewed_entries():
        surface = row["surface"]
        if "sudachi" in row and _LATIN.search(surface):
            spellings.setdefault(latin_registration_key(surface), set()).add(surface)
    return spellings


def registration_matches(lookup, surface, reading):
    """Fold Latin letters only for duplicates. Always verify against the actual dictionary."""
    forms = {surface: None}
    if _LATIN.search(surface):
        lower = latin_registration_key(surface)
        upper = re.sub("[a-z]", lambda m: m[0].upper(), lower)
        for form in (lower, upper):
            forms[form] = None
            forms[_LATIN.sub(lambda m: chr(ord(m[0]) + 0xFEE0), form)] = None
        forms.update(dict.fromkeys(sorted(_reviewed_spellings().get(lower, ()))))
    return (m for form in forms for m in lookup(form) if m.reading_form() == reading)


def registered(lookup, surface, reading):
    return any(registration_matches(lookup, surface, reading))


def proposal_key(entry):
    return json.dumps([entry["lemma"], entry["reading"]], ensure_ascii=False, separators=(",", ":"))


def disabled_pairs(rows):
    return {proposal_key({"lemma": row["surface"], "reading": row["reading"]})
            for row in rows if "sudachi" in row and row.get("disabled")}


def proposal_catalog(reports, published_keys):
    catalog = {}
    for report in reports:
        for entry in report["candidates"].values():
            if entry["status"] != "proposed" or "sudachi_pos" not in entry:
                continue
            key = proposal_key(entry["answer"])
            if key not in published_keys:
                continue
            pos = list(entry["sudachi_pos"])
            catalog[key] = pos if key not in catalog or catalog[key] == pos else None
    return catalog


def registration_rows(entry, pos, dictionary, templates):
    lemma, reading = entry["lemma"], entry["reading"]
    if registered(dictionary.lookup, lemma, reading):
        return []
    return template_rows(entry, pos, templates)


def matches_selected_form(selected, entry, pos, forms, lookup):
    """Only a conjugating entry may differ from the approved surface and reading."""
    if forms is None:
        return False
    if selected == (entry["lemma"], entry["reading"]):
        return True
    if not pos or pos[-1] != "終止形-一般":
        return False
    surface, reading = selected
    if not forms:  # Already registered.
        return any(m.dictionary_form() == entry["lemma"] and m.reading_form() == reading
                   for m in lookup(surface))
    if any((row["surface"], row["reading"]) == selected for row in forms):
        return True

    # Sudachi stores 着こなし and て separately. Account for endings joined by postprocessing.
    @cache
    def matches_tail(start, offset, previous):
        if start == len(surface):
            return offset == len(reading)
        if previous[0] == "助詞":
            return False
        for end in range(start + 1, len(surface) + 1):
            suffix = surface[start:end]
            for m in lookup(suffix):
                kana = m.reading_form()
                tag = (*m.part_of_speech(), m.surface(), m.dictionary_form())
                if (m.surface() == suffix and reading.startswith(kana, offset) and verb_ending(previous, tag)
                        and matches_tail(end, offset + len(kana), tag)):
                    return True
        return False

    return any(matches_tail(len(row["surface"]), len(row["reading"]),
                            (*row["sudachi"]["pos"], row["surface"], entry["lemma"]))
               for row in forms if row["surface"] and row["reading"]
               and surface.startswith(row["surface"]) and reading.startswith(row["reading"]))


def apply_reviewed_splits(forms, layouts):
    """Carry a shared B boundary through the final component's inflections."""
    base = registration_base(forms)
    pos = base["sudachi"]["pos"]
    prefix = next(iter(layouts.values()))[:-1]
    if (pos[0] in {"動詞", "形容詞"} and pos[-1] == "終止形-一般" and prefix
            and all(parts[:-1] == prefix for parts in layouts.values())):
        # template_rows replaces the last character of each lemma and reading.
        # Leave some of both stems in the final part, even for a zero ending.
        written, kana = map("".join, zip(*prefix))
        stem, sound = base["surface"][:-1], base["reading"][:-1]
        if (stem.startswith(written) and stem != written and sound.startswith(kana) and sound != kana):
            for form in forms:
                last = [form["surface"][len(written):], form["reading"][len(kana):]]
                form["sudachi"]["reviewed_parts"] = [*prefix, last]
            return True

    # Keep exact decisions when the cut depends on the ending. A postprocessed
    # ending has no row of its own, so defer if its split cannot be represented.
    if not layouts.keys() <= {(form["surface"], form["reading"]) for form in forms}:
        return False
    for form in forms:
        if parts := layouts.get((form["surface"], form["reading"])):
            form["sudachi"]["reviewed_parts"] = parts
    return True


def template_rows(entry, pos, templates):
    lemma, reading = entry["lemma"], entry["reading"]
    if pos is None:
        return None
    template = templates["templates"].get("/".join(pos))
    if template is None:
        return None
    if templates["core"] != version("SudachiDict-core"):
        raise ValueError("Registration templates require their pinned Sudachi core version")
    conjugates = pos[-1] == "終止形-一般"
    stem, kana = (lemma[:-1], reading[:-1]) if conjugates else (lemma, reading)
    forms = []
    for suffix, kana_suffix, form, left, right, cost in template["rows"]:
        surface, lexical_reading = stem + suffix, kana + kana_suffix
        spec = dict(connection=left, right_connection=right, cost=cost, pos=[*pos[:5], form])
        if conjugates and form != pos[-1]:
            spec.update(normalized=lemma, dictionary_form=[lemma, reading])
        forms.append(dict(surface=surface, reading=lexical_reading, sudachi=spec))
    if not any((row["surface"], row["reading"], row["sudachi"]["pos"]) == (lemma, reading, list(pos))
               for row in forms):
        return None
    return forms
