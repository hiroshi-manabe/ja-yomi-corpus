"""Build the annotation Sudachi user dictionary from the reviewed text source."""

import argparse
import csv
from functools import lru_cache
from hashlib import file_digest, sha256
from importlib.metadata import version
from importlib.resources import files
import json
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
REVIEWED = ROOT / "lexicon" / "reviewed.json"
GENERATED = ROOT / "local-data" / "lexicon"


@lru_cache(maxsize=1)
def reviewed_entries():
    return [row for row in json.loads(REVIEWED.read_bytes()) if not row.get("disabled")]


@lru_cache(maxsize=1)
def reading_corrections():
    return {(row["surface"], old): row["reading"]
            for row in reviewed_entries() for old in row.get("replaces", ())}


def corrected_reading(surface, reading):
    return reading_corrections().get((surface, reading), reading)


def build_annotation_dictionary(directory=GENERATED, *, source=REVIEWED):
    from sudachipy import sudachipy

    lexical_source = source.read_bytes()
    entries = [row for row in json.loads(lexical_source) if "sudachi" in row and not row.get("disabled")]
    if not entries:
        return None
    revision = sha256(lexical_source + Path(__file__).read_bytes()).hexdigest()
    release = f"{version('SudachiDict-core')}-{version('SudachiPy')}"
    # A source rebuild can change the native dictionary builder at the same version.
    with Path(sudachipy.__file__).open("rb") as extension:
        build = file_digest(extension, "sha256").hexdigest()
    destination = directory / f"sudachi-{release}-{revision[:16]}-{build[:16]}"
    compiled = destination / "user.dic"
    if compiled.is_file():
        return compiled
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    system = files("sudachidict_core").joinpath("resources", "system.dic")
    with TemporaryDirectory(dir=directory) as scratch:
        staged = Path(scratch) / "dictionary"
        staged.mkdir()
        user_csv = staged / "user.csv"
        with user_csv.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.writer(stream, lineterminator="\n")
            base_forms = {
                (row["surface"], row["reading"], tuple(row["sudachi"]["pos"][:5])): index
                for index, row in enumerate(entries)
                if row["sudachi"]["pos"][-1] == "終止形-一般"
            }
            for row in entries:
                word, kana, spec = row["surface"], row["reading"], row["sudachi"]
                left = spec["connection"]
                right = spec.get("right_connection", left)
                a_units = spec.get("a_units", ())
                a_split = "/".join(",".join(unit) for unit in a_units) if a_units else "*"
                form = spec.get("dictionary_form")
                # Sudachi 0.6.11 reads dictionary-form IDs as offsets in this
                # lexicon. The U prefix would encode a tagged ID used by splits.
                form_id = base_forms[(*form, tuple(spec["pos"][:5]))] if form else "*"
                writer.writerow([word, left, right, spec["cost"],
                                 word, *spec["pos"], kana, spec.get("normalized", word),
                                 form_id, "B" if a_units else "A", a_split, "*", "*", "*"])
        sudachipy.build_user_dic(system=str(system), lex=[user_csv], output=staged / "user.dic",
                                 description="ja-yomi-corpus reviewed readings")
        try:
            staged.rename(destination)
        except OSError:
            if not compiled.is_file():
                raise
    return compiled


def annotation_dictionary(*, source=REVIEWED, directory=GENERATED):
    from sudachipy import Config, Dictionary

    compiled = build_annotation_dictionary(directory, source=source)
    return Dictionary(dict="core", config=Config(user=[str(compiled)])) if compiled else Dictionary(dict="core")


if __name__ == "__main__":
    argparse.ArgumentParser(description=__doc__).parse_args()
    print(build_annotation_dictionary())
