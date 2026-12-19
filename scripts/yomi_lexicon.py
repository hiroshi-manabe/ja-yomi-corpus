"""Build the annotation Sudachi user dictionary from the reviewed text source."""

import argparse
import csv
from functools import lru_cache
from hashlib import file_digest, sha256
from importlib.metadata import version
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from yomi_sudachi_core import annotation_system_dictionary, excluded_headwords, system_reading_corrections
import yomi_sudachi_potentials as potentials
import yomi_b_candidates as reviewed_b

ROOT = Path(__file__).resolve().parents[1]
REVIEWED = ROOT / "lexicon" / "reviewed.json"
SUPPLEMENT = REVIEWED.with_name("sudachi-noun-supplement.tsv")
GENERATED = ROOT / "local-data" / "lexicon"


@lru_cache(maxsize=1)
def reviewed_entries():
    return [row for row in json.loads(REVIEWED.read_bytes()) if not row.get("disabled")]


@lru_cache(maxsize=1)
def reading_corrections():
    return {**system_reading_corrections(), **{
        (row["surface"], old): row["reading"] for row in reviewed_entries() for old in row.get("replaces", ())
    }}


def corrected_reading(surface, reading):
    return reading_corrections().get((surface, reading), reading)


def build_annotation_dictionary(directory=GENERATED, *, source=REVIEWED):
    from sudachipy import Dictionary, sudachipy
    import yomi_dictionary_registration as registration

    lexical_source = source.read_bytes()
    entries = [row for row in json.loads(lexical_source) if "sudachi" in row and not row.get("disabled")
               and row["surface"] not in excluded_headwords()]
    supplement = SUPPLEMENT.read_bytes()
    existing = {(row["surface"], row["reading"]) for row in entries}
    system = annotation_system_dictionary(GENERATED)
    for line in supplement.decode().splitlines():
        if not line or line.startswith("#"):
            continue
        surface, reading, *options = line.split("\t")
        template = options[0] if options else ""
        cost = int(options[1]) if len(options) > 1 else 5500
        numeral = template == "名詞/数詞/*/*/*/*"
        if template and not numeral:
            forms = registration.registration_rows(
                {"lemma": surface, "reading": reading}, template.split("/"),
                Dictionary(dict=str(system)), json.loads(potentials.TEMPLATES.read_bytes()),
            )
            if forms is None:
                raise ValueError(f"No Sudachi inflection template for {surface}")
            entries.extend(forms)
            continue
        if (surface, reading) not in existing and surface not in excluded_headwords():
            entries.append({"surface": surface, "reading": reading, "sudachi": {
                "pos": template.split("/") if numeral else ["名詞", "普通名詞", "一般", "*", "*", "*"],
                "connection": 5037 if numeral else 5146, "cost": cost,
            }})
    splits = {key: parts for key, parts in reviewed_b.b_decisions().items() if len(parts) > 1}
    revision = sha256(lexical_source + supplement + Path(__file__).read_bytes() + system.name.encode()
                      + Path(registration.__file__).read_bytes() + Path(potentials.__file__).read_bytes()
                      + potentials.TEMPLATES.read_bytes() + reviewed_b.SOURCE.read_bytes()
                      + Path(reviewed_b.__file__).read_bytes() + json.dumps(splits, sort_keys=True).encode()).hexdigest()
    release = f"{version('SudachiDict-core')}-{version('SudachiPy')}"
    # A source rebuild can change the native dictionary builder at the same version.
    with Path(sudachipy.__file__).open("rb") as extension:
        build = file_digest(extension, "sha256").hexdigest()
    destination = directory / f"sudachi-{release}-{revision[:16]}-{build[:16]}"
    compiled = destination / "user.dic"
    if compiled.is_file():
        return compiled
    reviewed_b.register_b_entries(entries, system, json.loads(potentials.TEMPLATES.read_bytes()))
    entries.extend(list(potentials.potential_rows(system, entries)))
    if splits or any(row["sudachi"].get("reviewed_parts") for row in entries):
        reviewed_b.apply_splits(entries, system, splits)
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    with TemporaryDirectory(dir=directory) as scratch:
        staged = Path(scratch) / "dictionary"
        staged.mkdir()
        user_csv = staged / "user.csv"
        with user_csv.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.writer(stream, lineterminator="\n")
            base_forms = {
                (row["surface"], row["reading"], tuple(row["sudachi"]["pos"][:5])): index
                for index, row in enumerate(entries)
                if row["sudachi"]["pos"][-1] == "終止形-一般" and row["sudachi"]["connection"] != -1
            }
            for row in entries:
                word, kana, spec = row["surface"], row["reading"], row["sudachi"]
                left = spec["connection"]
                right = spec.get("right_connection", left)
                a_units = spec.get("a_units", ())
                a_split = "/".join(",".join(unit) for unit in a_units) if a_units else "*"
                b_split = spec.get("b_split", "*")
                kind = "C" if b_split != "*" else "B" if a_units else "A"
                form = spec.get("dictionary_form")
                # Sudachi 0.6.11 reads dictionary-form IDs as offsets in this
                # lexicon. The U prefix would encode a tagged ID used by splits.
                form_id = base_forms[(*form, tuple(spec["pos"][:5]))] if form else "*"
                # Prefer lexical compounds (激戦地, 激戦｜場) to a productive
                # slang prefix, while still allowing 激｜萌え. Keep review history intact.
                cost = spec["cost"]
                if (word, kana, spec["pos"][0]) == ("激", "ゲキ", "接頭辞"):
                    cost = max(cost, 11500)
                elif (word, kana, spec["pos"][0]) == ("爆", "バク", "接頭辞"):
                    cost = max(cost, 18000)  # 爆発音, not 爆｜発音
                writer.writerow([word, left, right, cost,
                                 word, *spec["pos"], kana, spec.get("normalized", word),
                                 form_id, kind, a_split if a_units else b_split, b_split, "*", "*"])
        sudachipy.build_user_dic(system=str(system), lex=[user_csv], output=staged / "user.dic",
                                 description="ja-yomi-corpus reviewed and generated entries")
        try:
            staged.rename(destination)
        except OSError:
            if not compiled.is_file():
                raise
    return compiled


def annotation_dictionary(*, source=REVIEWED, directory=GENERATED):
    from sudachipy import Config, Dictionary

    compiled = build_annotation_dictionary(directory, source=source)
    system = str(annotation_system_dictionary(GENERATED))
    config = Config(user=[str(compiled)])
    return Dictionary(dict=system, config=config)


if __name__ == "__main__":
    argparse.ArgumentParser(description=__doc__).parse_args()
    print(build_annotation_dictionary())
