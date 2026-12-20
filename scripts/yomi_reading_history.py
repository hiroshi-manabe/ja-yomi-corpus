"""Conservative first-pass reading defaults learned from completed reviews."""
from collections import Counter, defaultdict
import json
import re

from bccwj_ruby import dictionary_readings
from yomi_lexicon import annotation_dictionary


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
        if (count < 50 or len(documents[word]) < 20 or len(readings[word]) != 1
                or not re.fullmatch(r"[一-鿿ぁ-ゖァ-ヺー々]{2,}", word)
                or not re.search(r"[一-鿿]", word) or re.search(r"[一二三四五六七八九十百千万億兆〇零]", word)):
            continue
        reading, = readings[word]
        entries = dictionary.lookup(word)
        if (any(m.dictionary_id() == 0 for m in entries)
                and not any(m.part_of_speech()[1] == "固有名詞" for m in entries)
                and dictionary_readings(word, dictionary) == (reading,)):
            defaults[word] = reading
    return defaults
