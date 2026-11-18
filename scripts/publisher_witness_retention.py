"""Compare verified publisher occurrences with a complete local selection, without fetching source text."""

import argparse
import hashlib
import json
from pathlib import Path

import selection_manifest as manifest
import source_snapshot as source

DOCS = Path(__file__).resolve().parents[1] / "docs"
STRUCTURE = "literary-publisher-structure-replay.json"
CONTEXT = "literary-publisher-body-coverage.json"
WITNESSES_SHA256 = "557ff593dc7f8a60837f90ba31d8af5dcf9f2d312725dd17344362aed3a73f35"


def digest(value):
    return hashlib.sha256(manifest.canonical(value)).hexdigest()


def load_witnesses():
    structure = json.loads((DOCS / STRUCTURE).read_bytes())
    context = json.loads((DOCS / CONTEXT).read_bytes())
    if (
        structure["source_revision"] != source.REVISION
        or context["source_revision"] != source.REVISION
        or structure["polished_policy"] != context["polished_policy"]
    ):
        raise ValueError("The source or polished witness policies differ")
    rows = [
        [key, site, "publisher_" + "_and_".join(editions)]
        for site, panel in structure["by_publisher"].items()
        for key, editions in panel["confirmed_sentence_id_sha256"].items()
    ]
    reviewed = context["separate_previously_reviewed_narration"]
    rows.extend(
        [key, reviewed["publisher"], "reviewed_narration"]
        for key in reviewed["positive_sentence_id_sha256"]
    )
    if digest(sorted(rows)) != WITNESSES_SHA256 or len({r[0] for r in rows}) != len(rows):
        raise ValueError("The published positive witness commitments have changed")
    return rows, context["polished_policy"], context["inventory_sha256"]


def find_observed(directory, inventory, witnesses):
    """Read validated occurrence blocks and bind the scan to each verified inventory shard."""
    wanted = {row[0] for row in witnesses}
    found = set()
    policy = inventory["policy_sha256"]
    for shard, receipt in zip(source.shards(), inventory["shards"], strict=True):
        if shard.number != receipt["number"]:
            raise ValueError("Unexpected shard order")
        with manifest.ShardManifest(directory, shard, policy, readonly=True) as db:
            logical = hashlib.sha256(db.header)
            for group, entries, block_digest, disposition in db.blocks(with_disposition=True):
                logical.update(
                    manifest.canonical(
                        [
                            group.number,
                            group.first_row,
                            group.rows,
                            disposition,
                            len(entries),
                            block_digest.hex(),
                        ]
                    )
                    + b"\n"
                )
                for entry in entries:
                    key = hashlib.sha256(entry.sentence_id.encode("ascii")).hexdigest()
                    if key in wanted:
                        found.add(key)
            if logical.hexdigest() != receipt["logical_sha256"]:
                raise ValueError("Local occurrence blocks differ from the complete inventory")
    return found


def summarize(witnesses, found):
    populations = {}
    for key, site, evidence in witnesses:
        count = populations.setdefault(site, {}).setdefault(evidence, {"verified": 0, "retained": 0})
        count["verified"] += 1
        count["retained"] += int(key in found)
    return populations


def compare(directory, *, polished_inventory=None):
    witnesses, polished_policy, expected_preview = load_witnesses()
    config = json.loads((directory / "policy.json").read_bytes())
    policy = digest(config)
    if polished_inventory is None:
        complete = json.loads((directory / "assembly.json").read_bytes())
        if (
            config.get("method") != "limit_identical_surfaces"
            or complete["policy_sha256"] != policy
            or complete["complete_shards"] != len(source.shards())
        ):
            raise ValueError("Expected a complete assembled selection")
        inventory = manifest._inventory(directory, policy, replay=False)
        if inventory["sentences"] != complete["sentences"]:
            raise ValueError("The complete local inventory disagrees with the assembly receipt")
        stage = "assembled"
    else:
        inventory = json.loads(polished_inventory.read_bytes())
        if (
            policy != polished_policy
            or inventory["policy_sha256"] != policy
            or digest(inventory) != expected_preview
        ):
            raise ValueError("Expected the pinned complete polished inventory")
        stage = "polished_control"
    found = find_observed(directory, inventory, witnesses)
    return {
        "source_revision": source.REVISION,
        "stage": stage,
        "selection_policy_sha256": policy,
        "inventory_sha256": digest(inventory),
        "witnesses_sha256": WITNESSES_SHA256,
        "source_reports": [STRUCTURE, CONTEXT],
        "fineweb2_selected_occurrences": inventory["sentences"],
        "by_publisher_and_evidence": summarize(witnesses, found),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="The assembled candidates directory")
    parser.add_argument(
        "--polished-inventory",
        type=Path,
        help="Instead compare the polished candidates directory to this pinned complete inventory",
    )
    args = parser.parse_args()
    print(
        json.dumps(
            compare(args.directory, polished_inventory=args.polished_inventory),
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        )
    )
