"""Conservative first-pass reading defaults learned from completed reviews."""
import json
import re
from collections import Counter, defaultdict
from functools import cache
from pathlib import Path

from bccwj_ruby import dictionary_readings, katakana
from yomi_lexicon import annotation_dictionary

CONFLICTS = Path(__file__).resolve().parents[1] / "lexicon" / "history-reading-conflicts.tsv"


@cache
def history_conflicts():
    return {tuple(line.split("\t")) for line in CONFLICTS.read_text(encoding="utf-8").splitlines()
            if line and not line.startswith("#")}


def eligible_spelling(word):
    return (re.fullmatch(r"[一-鿿ぁ-ゖァ-ヺー々]+", word) and re.search(r"[一-鿿]", word)
            and not re.search(r"[一二三四五六七八九十百千万億兆〇零]", word))


def stem_splits(word):
    for i in range(len(word) - 1, 0, -1):
        if not "ぁ" <= word[i] <= "ゖ":
            break
        yield word[:i], word[i:]


def unambiguous(word, reading, entries, dictionary):
    return (not any(m.part_of_speech()[1] == "固有名詞" for m in entries)
            and dictionary_readings(word, dictionary) == (reading,))


def history_default(dictionary, word, reading, count, documents):
    if count < 10 or documents < 5 or not eligible_spelling(word):
        return None
    entries = dictionary.lookup(word)
    if entries:
        if (count < 20 or documents < 10 or not any(m.dictionary_id() == 0 for m in entries)
                or not unambiguous(word, reading, entries, dictionary)):
            return None
        # Preserve the original high-support whole-word rule.
        if len(word) >= 2 and count >= 50 and documents >= 20:
            return reading
        if ((word, reading) not in history_conflicts()
                and any(m.dictionary_id() == 0 and katakana(m.reading_form()) == reading for m in entries)):
            return reading
        return None

    # Count exact inflections independently. Pin every valid stem so that the
    # actual raw B split can be checked without a dictionary lookup at use time.
    if (word, reading) in history_conflicts():
        return None
    stems = []
    for stem, ending in stem_splits(word):
        if not reading.endswith(katakana(ending)):
            continue
        prefix = reading[:-len(ending)]
        entries = dictionary.lookup(stem)
        if (any(m.dictionary_id() == 0 and m.part_of_speech()[0] in ("動詞", "形容詞")
                and katakana(m.reading_form()) == prefix for m in entries)
                and unambiguous(stem, prefix, entries, dictionary)):
            stems.append(stem)
    if stems:
        return {"reading": reading, "stems": stems}
    return None


def frequent_readings(bundle):
    """Use only exact, unanimous targets that also have one dictionary reading."""
    counts = Counter()
    documents = defaultdict(set)
    readings = defaultdict(set)
    for entry in json.loads((bundle / "index.json").read_bytes())["documents"]:
        if entry["state"] != "completed" or entry.get("skipped"):
            continue
        path = bundle / "documents" / f'{entry["number"]}.json'
        doc = json.loads(path.read_bytes())
        if doc["revision"] != entry["revision"]:
            raise ValueError(f"Review history changed while reading {path}")
        if doc.get("skipped"):
            continue
        for row in doc["sentences"]:
            if row["status"] != "draft":
                continue
            for unit in row.get("units", ()):
                if not unit.get("target"):
                    continue
                word = unit["surface"]
                readings[word].add(unit.get("reading"))
                if unit.get("reading") and not unit.get("review"):
                    counts[word] += 1
                    documents[word].add(entry["number"])

    dictionary = annotation_dictionary()
    defaults = {}
    for word, count in counts.items():
        if len(readings[word]) == 1:
            reading, = readings[word]
            if value := history_default(dictionary, word, reading, count, len(documents[word])):
                defaults[word] = value
    return defaults
