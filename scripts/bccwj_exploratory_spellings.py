"""Count ten literal spellings on original, reconstructed samples of the licensed 2011 BCCWJ core."""
import argparse
import hashlib
import json
from collections import Counter
from itertools import groupby
from pathlib import Path
from zipfile import ZipFile

from kanji_pair_pilot import reconstruct_sample


FORMS = ("地方交付税", "選挙権", "文字コード", "データベース監査", "半導体",
         "セル・ライブラリ", "セルライブラリ", "脚本", "映画祭", "時代考証")
WEIGHTS = {"PB": 1, "PM": 1, "PN": 0.5, "OW": 0.5, "OC": 1, "OY": 1}
TABLE = "core_SUW.txt"
TABLE_SHA256 = "c684ba32de6ce87989fc7826ef9a9caaf5d2ffe2bda335af079f319d1ad9de3b"


def measure(path):
    digest = hashlib.sha256()
    seen, denominators = set(), Counter()
    occurrences, support = Counter(), Counter()
    with ZipFile(path) as archive, archive.open(TABLE) as stream:
        byte_count = archive.getinfo(TABLE).file_size

        def rows():
            for raw in stream:
                digest.update(raw)
                yield raw.decode("utf-8").rstrip("\r\n").split("\t")

        for key, group in groupby(rows(), key=lambda row: (row[0], row[1])):
            register, _ = key
            if key in seen or register not in WEIGHTS:
                raise ValueError("Unexpected repeated sample or unknown core register")
            seen.add(key)
            denominators[register] += 1
            original = reconstruct_sample(group)
            for form in FORMS:
                count = original.count(form)
                if count:
                    occurrences[form, register] += count
                    support[form, register] += 1
    if digest.hexdigest() != TABLE_SHA256:
        raise ValueError("Expected the original licensed 2011 core short-unit table")

    forms = {}
    for form in FORMS:
        registers = {r: {"occurrences": occurrences[form, r], "samples": support[form, r]}
                     for r in WEIGHTS if occurrences[form, r]}
        forms[form] = {"occurrences": sum(v["occurrences"] for v in registers.values()),
                       "samples": sum(v["samples"] for v in registers.values()),
                       "weighted_occurrences": sum(v["occurrences"] * WEIGHTS[r] for r, v in registers.items()),
                       "registers": registers}
    with path.open("rb") as compressed:
        archive_hash = hashlib.file_digest(compressed, "sha256").hexdigest()
    return {"source": "BCCWJ 2011 core", "member": TABLE, "table_sha256": digest.hexdigest(),
            "table_bytes": byte_count, "archive_sha256": archive_hash,
            "method": "Count literal substrings in each reconstructed original sample with its spelling preserved. "
                      "Collapse duplicate original offset pairs and break matches at source gaps. "
                      "Sample support counts each matching sample once. Weights apply to occurrences.",
            "samples": len(seen), "samples_by_register": dict(denominators),
            "occurrence_weights": WEIGHTS, "forms": forms}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("core_zip", type=Path, help="Licensed 2011 core_SUW.zip")
    args = cli.parse_args()
    print(json.dumps(measure(args.core_zip), ensure_ascii=False, indent=2))
