"""Verify first-12 precision coverage of 地方交付税 using the required adjacent pair 付税.

Run with the selection interpreter: scripts/verify_local_allocation_tax.py STATE core_SUW.zip
--subset-report PRIVATE_REPORT.json. Only pair-positive shards require a source replay.
"""

import argparse
import hashlib
import json
from pathlib import Path

import coverage_final as coverage
import selection_manifest as manifest
import source_snapshot as source
from bccwj_exploratory_spellings import FORMS

OLD = "90d22e9c7ded437c8d4df106251b8be2eb7c2ac060858199133dfda968ef647e"
NEW = "5ea2afbe408f226553be1746476b62c3ddfff8721cee5c3ccb052921768fed9f"
CORE = "3e36a37557d62b5ff1d8d2b5a68dfc6da0b805139f0be6591d1153b38b2aca51"
POLICY = "b65df807d14dd4d41db997a87cb410fc665e5edb2c5a5a7193391e0f76e654d6"
LOGICAL = "a2ffb180526a584cd97654e738a7bf72ca8c26c5cb38203f0be91fb8f8f75bc7"
TERM = "地方交付税"
PAIR = "pair/付税"


def digest(value):
    return hashlib.sha256(manifest.canonical(value)).hexdigest()


def verify(state, core, report_path):
    if hashlib.sha256(Path(coverage.__file__).read_bytes()).hexdigest() != (
        "d34256a3c82d58c53c5c5f2d0bd0631e8a3ce777110a3e047f8523b7375be6e0"
    ):
        raise ValueError("Use the coverage implementation from revision 8afdb82")
    q5 = state / "candidate-05-precision/candidates"
    cache = state / "coverage"
    settings = json.loads((q5 / "policy.json").read_bytes())
    table = coverage.reference(core, 5)
    if (
        digest(settings) != POLICY
        or table["sha256"] != CORE
        or PAIR not in table["frequent"]
        or PAIR not in set(coverage.forms(TERM))
    ):
        raise ValueError("Unexpected precision inventory or missing counted reference pair")
    older = {}
    shard_hashes = []
    for sh in source.shards()[:12]:
        receipt = json.loads((q5 / "provenance" / f"{sh.number:03}.json").read_bytes())["refined"]
        with manifest.ShardManifest(q5, sh, POLICY, readonly=True) as db:
            if db.summary(frame=manifest.expected_frame(settings, sh)) != receipt:
                raise ValueError("A precision shard does not match its completion receipt")
        shard_hashes.append(receipt["logical_sha256"])
        st = coverage.read_checkpoint(cache / OLD / f"{sh.number:03}.json.gz", OLD, shard_hashes[-1])
        if st["shard"] != sh.number or st["sentences"] != receipt["sentences"]:
            raise ValueError("A prior coverage checkpoint has unexpected geometry or volume")
        older[sh.number] = st
    pair_counts = [st["counts"].get(PAIR, 0) for st in older.values()]
    positive = [n for n, count in enumerate(pair_counts) if count]
    if digest(shard_hashes) != LOGICAL or positive != [1, 4, 8]:
        raise ValueError("First-12 coverage or the bounded reread frame changed")
    recalculated = coverage.assess(q5, table, 1, numbers=positive, checkpoints=cache, coalesce=True)
    if recalculated["ordered_logical_hashes_sha256"] != digest([shard_hashes[n] for n in positive]):
        raise ValueError("The subset survey used a different occurrence inventory")
    new_keys = {"probe/follow_up_spelling/" + term for term in FORMS}
    for n in positive:
        st = coverage.read_checkpoint(cache / NEW / f"{n:03}.json.gz", NEW, shard_hashes[n])
        old = older[n]
        if {
            k: (
                {f: v for f, v in val.items() if f not in new_keys}
                if k in {"counts", "support", "sites"}
                else val
            )
            for k, val in st.items()
        } != old:
            raise ValueError("An earlier counter or coverage statistic changed during source replay")
    manifest._publish(report_path, manifest.canonical(recalculated) + b"\n")
    values = recalculated["reading_and_genre_probes"]
    return {
        "source_revision": source.REVISION,
        "precision_policy": POLICY,
        "prior_plan": OLD,
        "expanded_plan": NEW,
        "core_sha256": CORE,
        "reference_minimum_samples": 5,
        "required_pair": PAIR,
        "required_pair_reference_samples": table["frequent"][PAIR][0],
        "ordered_first12_logical_sha256": LOGICAL,
        "checked_shards": list(older),
        "required_pair_occurrences_by_shard": pair_counts,
        "first12_selected_centers": sum(st["sentences"] for st in older.values()),
        "first12_contributing_documents": sum(st["documents"] for st in older.values()),
        "exact_first12": {TERM: values["follow_up_spelling/" + TERM]},
        "positive_pair_shards": positive,
        "positive_shards_selected_centers": recalculated["sentences_replayed"],
        "positive_shards_contributing_documents": recalculated["contributing_documents"],
        "positive_shards_coverage_report_sha256": digest(recalculated),
        "lower_bounds_first12_from_positive_shards": {
            term: values["follow_up_spelling/" + term] for term in FORMS if term != TERM
        },
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("state", type=Path)
    parser.add_argument("core", type=Path)
    parser.add_argument(
        "--subset-report", type=Path, required=True, help="Private path for complete three-shard report"
    )
    args = parser.parse_args()
    print(
        json.dumps(
            verify(args.state, args.core, args.subset_report), ensure_ascii=False, sort_keys=True, indent=2
        )
    )
