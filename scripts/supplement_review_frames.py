"""Recover coarse source reservations for the original register and topic supplement reviews."""

import hashlib
import random
from functools import cache

import compare_selection
import source_snapshot as source
from selection_manifest import canonical

REGISTER_FRAMES = ((20261119449, 500, 48), (20261119459, 1250, 64))
TOPIC_SEEDS = (20261119545, 20261119546, 20261119547, 20261119575, 20261119576, 20261119577)
ROWS_SHA256 = "0fa78ee2e05dd12077e49e36b7cf00bb1a35f8e41f2cafbc48daf3079ecf8a80"


def _blocks(seed, width, count, *, include_partial):
    population = source.POPULATION
    block_count = (population + width - 1) // width if include_partial else population // width
    for block in random.Random(seed).sample(range(block_count), count):
        yield from range(block * width, min((block + 1) * width, population))


@cache
def reserved_rows():
    """Return the frozen union of 107,071 discovery-frame rows; read no document text."""
    prior = set().union(*compare_selection.frames())
    rows = {
        row
        for seed, width, count in REGISTER_FRAMES
        for row in _blocks(seed, width, count, include_partial=False)
        if row not in prior
    }
    for seed in TOPIC_SEEDS:
        rows.update(_blocks(seed, 32, 16, include_partial=True))
    if (
        source.REVISION != "af9c13333eb981300149d5ca60a8e9d659b276b9"
        or len(rows) != 107071
        or hashlib.sha256(canonical(sorted(rows))).hexdigest() != ROWS_SHA256
    ):
        raise ValueError("The previously reviewed supplement discovery frames have changed")
    return frozenset(rows)
