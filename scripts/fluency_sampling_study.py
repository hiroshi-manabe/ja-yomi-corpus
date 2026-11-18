"""Compare source thinning and optional full fluency scoring on a bounded candidate frame."""

import hashlib
import json
import re
import unicodedata
from pathlib import Path

from coverage_final import FOCUS_TERMS, FORM_PROBES
from source_snapshot import REVISION

SEED = 20261119713


def protected_markers():
    evidence = Path(__file__).resolve().parents[1] / "docs" / "reference-spelling-survey.json"
    scarce = json.loads(evidence.read_bytes())["reference_forms_in_fewer_than_four_sites"]
    spellings = {word.split("/", 1)[1] for word in scarce} | set(FOCUS_TERMS) | {"七五三"}
    names = (
        "topic_cue/adult",
        "topic_cue/fiction",
        "topic_cue/technical",
        "computer_api",
        "adult_games",
        "erotic_literature",
        "sex_education",
        "kana_sex",
        "mature_woman",
        "married_woman",
    )
    return re.compile(
        "|".join([re.escape(x) for x in sorted(spellings)] + [FORM_PROBES[k].pattern for k in names])
    )


def sampling_status(row, text, shortlisted, markers):
    if not shortlisted:
        return "keep_without_inference"
    if markers.search(unicodedata.normalize("NFKC", text)):
        return "score_protected"
    encoded = f"{SEED}:{REVISION}:{row}".encode("ascii")
    if int.from_bytes(hashlib.sha256(encoded).digest(), "big") % 4 == 0:
        return "score_random"
    return "omitted_by_sampling"


def kept_by_option(status, flagged, option):
    if status == "keep_without_inference":
        return True
    if option == "omit_shortlist":
        return False
    if option == "full_model":
        return not flagged
    if option == "sample_and_protect":
        return status.startswith("score_") and not flagged
    raise ValueError("Unknown source selection option")


def matched_controls(counts_by_row, selected, *, draws=100, seed=20261119714):
    import random
    from collections import defaultdict

    groups = defaultdict(list)
    for row in sorted(counts_by_row):
        groups[counts_by_row[row]].append(row)
    amounts = {size: len(set(rows) & selected) for size, rows in groups.items()}
    rng = random.Random(seed)
    for _ in range(draws):
        yield set().union(*(rng.sample(groups[size], amounts[size]) for size in sorted(groups)))
