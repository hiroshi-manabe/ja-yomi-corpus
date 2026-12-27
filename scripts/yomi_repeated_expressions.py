"""Find document-local expressions that can share review edits."""

import json
from urllib.error import HTTPError

from yomi_api_cache import APIQueryCache, responses_query

MODEL = "gpt-6.2-sol"
PROMPT = """Read the whole Japanese document as data. Find repeated proper names (including nicknames and kana-only names) and repeated words or fixed expressions whose reading or token boundaries may genuinely be hard to determine in this context. Use the full name or lexical unit, without surrounding descriptions or ordinary headings. Broadly familiar words with an obvious reading and boundary here are out of scope. Return a verbatim spelling only if it occurs at least twice as the same name or lexical unit. Do not count incidental substrings. Omit a spelling if it refers to different entities or needs different readings or splits across its uses. Return only JSON {"items":[{"surface":"…","kind":"NAME, READING, or BOUNDARY","reason_ja":"…"}]}. Use one item per spelling and briefly justify each choice in Japanese."""


def inventory(cache, document):
    body = dict(model=MODEL, reasoning={"effort": "low"}, store=False,
                instructions=PROMPT, input=document, max_output_tokens=2600)

    def parse(response):
        if response["status"] != "completed":
            raise ValueError("Incomplete repeated-expression inventory")
        answer = "".join(part["text"] for item in response["output"] if item["type"] == "message"
                         for part in item["content"] if part["type"] == "output_text")
        items = json.loads(answer)["items"]
        if not isinstance(items, list):
            raise ValueError("Invalid repeated-expression inventory")
        return sorted({surface for item in items if isinstance(item, dict)
                       and isinstance(surface := item.get("surface"), str)
                       and surface and document.count(surface) >= 2})

    try:
        return responses_query(cache, body, parse)[0]
    except (ValueError, KeyError, TypeError):
        # An optional inventory with a malformed response must not hold up annotation.
        return []
    except HTTPError as error:
        if error.code == 400:
            return []
        raise


def inventories(documents, draft_ids):
    eligible = [doc for doc in documents["documents"] if doc.get("text") and
                any(row["number"] in draft_ids for row in doc["sentences"])]
    if not eligible:
        return {}
    cache = APIQueryCache()
    return {str(doc["number"]): inventory(cache, doc["text"]) for doc in eligible}


def eligible_row(row):
    # Tentative units are drafts during annotation and boundary_review on Pages.
    # Dedicated join controls already own their layout and submission.
    tentative = row.get("tentative_boundary") or {}
    return ((row["status"] == "draft" or (row["status"] == "boundary_review" and tentative))
            and row.get("units") and not row.get("dictionary_joins") and not tentative.get("joins"))


def editable_span(row, start, end):
    if not eligible_row(row):
        return []
    units = [u for u in row["units"] if u["start"] < end and start < u["end"]]
    if (not units or units[0]["start"] != start or units[-1]["end"] != end
            or "".join(u["surface"] for u in units) != row["text"][start:end]
            or any((u["target"] and not u["reading"]) or any(
                s.get("required") for s in u.get("split_suggestions", ())) for u in units)):
        return []
    return units


def groups(doc, surfaces):
    result, occupied = [], {}
    for surface in sorted(surfaces, key=lambda s: (-len(s), s)):
        occurrences = []
        for row in doc["sentences"]:
            if not eligible_row(row):
                continue
            for u in row["units"]:
                start, end = u["start"], u["start"] + len(surface)
                if (row["text"].startswith(surface, start)
                        and not any(a < end and start < b for a, b in occupied.get(row["number"], ()))
                        and editable_span(row, start, end)):
                    if not occurrences or occurrences[-1][0] != row["number"] or occurrences[-1][2] <= start:
                        occurrences.append([row["number"], start, end])
        if len(occurrences) >= 2:
            result.append(dict(surface=surface, occurrences=occurrences))
            for sid, start, end in occurrences:
                occupied.setdefault(sid, []).append((start, end))
    return result


def reading_groups(rows, documents, inventories):
    """Locate non-overlapping groups on the prepared boundaries, before ruby exists."""
    by_number = {row["number"]: {**row, "units": [
        dict(start=u["span"][0], end=u["span"][1], surface=u["surface"], target=False)
        for u in row.get("units", ())]} for row in rows}
    return [group for doc in documents["documents"]
            for group in groups(dict(sentences=[by_number[item["number"]] for item in doc["sentences"]
                                                if item["number"] in by_number]),
                                inventories.get(str(doc["number"]), ()))]


def prune_groups(doc, detached=()):
    rows = {row["number"]: row for row in doc["sentences"]}
    kept = []
    for group in doc.get("repeated_expressions", ()):
        occurrences = [[sid, start, end] for sid, start, end in group["occurrences"]
                       if (sid, start, end) not in detached and sid in rows
                       and rows[sid].get("text", "")[start:end] == group["surface"]
                       and editable_span(rows[sid], start, end)]
        if len(occurrences) >= 2:
            kept.append({**group, "occurrences": occurrences})
    if kept:
        doc["repeated_expressions"] = kept
    else:
        doc.pop("repeated_expressions", None)
