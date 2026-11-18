"""Read-only occurrence matcher for one independently corroborated locality template."""
import gzip
import hashlib
from functools import cache
import json
import re
from pathlib import Path
from urllib.parse import urlsplit

from passage_methods import source_fragments
import source_snapshot as source


REGISTRY = Path(__file__).resolve().parents[1] / "docs/tutoring-reuse-registry.json"
PLACEHOLDER = "{PLACE}"
PLACE = re.compile(r"(?m)^\|地名\|\|([^|\r\n]+)\|$")
POSTAL = re.compile(r"(?m)^\|ユウビンバンゴウ\|\|([^|\r\n]+)\|$")
ADDRESS = re.compile(r"(?m)^\|住所など\|\|([^|\r\n]+)\|$")


def signature(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def load_registry():
    rules = json.loads(REGISTRY.read_bytes())
    if rules["source_revision"] != source.REVISION:
        raise ValueError("Wrong source revision for tutoring reuse registry")
    if any(record["distinct_localities"] < 2 or record["slots"] != 0
           for record in rules["later_confirmed"].values()):
        raise ValueError("An uncorroborated or unregistered later surface needs review")
    return rules


@cache
def registered_places():
    path = REGISTRY.with_name("tutoring-reuse-postal-labels.txt.gz")
    data = gzip.decompress(path.read_bytes())
    if hashlib.sha256(data).hexdigest() != "3206c026d3323bf46b471edf8b983bb1793ebe7bfa3a02a1ef2b8580d47352f2":
        raise ValueError("Registered postal labels differ from the checked release")
    return frozenset(data.decode("utf-8").split("\n"))


def locate(record, rules):
    """Return (locality, verbatim first line) only for the exact verified introduction."""
    host = urlsplit(record["url"]).hostname or ""
    if signature(host) != rules["hostname_sha256"]:
        return None
    text = record["text"]
    places, postcodes, addresses = PLACE.findall(text), POSTAL.findall(text), ADDRESS.findall(text)
    if (len(places) != 1 or len(postcodes) != 1 or len(addresses) != 1
            or not re.fullmatch(r"[0-9]{3}-[0-9]{4}", postcodes[0])):
        return None
    place, = places
    intro = text.partition("\n")[0]
    if (not addresses[0].endswith(place) or place != place.strip()
            or PLACEHOLDER in text or intro.count(place) != 6
            or signature(intro.replace(place, PLACEHOLDER)) != rules["intro_normalized_sha256"]):
        return None
    return place, intro


def matched_spans(record, rules):
    """Classify only individual exact occurrences at their verified paragraph positions."""
    located = locate(record, rules)
    if located is None:
        return {}
    place, intro = located
    parts = list(source_fragments(intro))
    if len(parts) != 5:
        return {}
    matches = {(p.start, p.end): "localized_introduction" for p in parts} if place in registered_places() else {}
    text = record["text"]
    lines = text.split("\n")
    if (len(lines) < 3 or signature(lines[-2]) != rules["heading_sha256"]
            or lines.count(lines[-2]) != 1):
        return matches
    last = lines[-1]
    offset = len(text) - len(last)
    for p in source_fragments(last):
        surface = p.text.replace(place, PLACEHOLDER)
        if signature(surface) in rules["later_confirmed"]:
            matches[(offset + p.start, offset + p.end)] = "repeated_later_promotion"
    return matches


def reviewed_public_row(row):
    data = _reservation()
    return signature(f"tutoring-reviewed:{source.REVISION}:{row}") in data["row_commitments"]


def reserved_rows():
    data = _reservation()
    return {row for start, length in data["blocks"] for row in range(start, start + length)}


@cache
def _reservation():
    path = REGISTRY.with_name("tutoring-reuse-reservation.json")
    data = json.loads(path.read_bytes())
    if (hashlib.sha256(path.read_bytes()).hexdigest() != "e61321261cc0c2caef3cf17400fb2b24977c1a88352af4b518c5ab357c570d22"
            or data["revision"] != source.REVISION or data["documents"] != len(data["blocks"])
            or data["documents"] != len(set(data["row_commitments"]))
            or not all(0 <= s < s + n <= source.POPULATION and 0 < n <= 32 for s,n in data["blocks"])):
        raise ValueError("Invalid discovery reservation")
    return data
