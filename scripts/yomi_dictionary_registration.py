"""Register reviewed proposals using POS and inflection templates from Sudachi core."""
from importlib.metadata import version
import json

from yomi_lexicon import REVIEWED

TEMPLATES = REVIEWED.with_name("registration-templates.json")


def proposal_key(entry):
    return json.dumps([entry["lemma"], entry["reading"]], ensure_ascii=False, separators=(",", ":"))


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
    if any(m.reading_form() == reading and tuple(m.part_of_speech()) == tuple(pos)
           for m in dictionary.lookup(lemma)):
        return []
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
