"""Evaluate incremental privacy coverage on reserved sources with aggregate-only output."""

import argparse
import collections
import hashlib
import json
import random
import subprocess
from pathlib import Path

import body_selection
import fineweb_pilot
import privacy_context
from privacy_screen import private_spans, public_fragment_mask
from source_snapshot import selected_rows


SEED = 20261119423


def snippets(parts, i):
    # Never write these excerpts or affected coordinates. The reviewer reads
    # transient source context even if final selection would withhold the page.
    def region(a, b):
        return " ".join(p.text for p in parts[max(a, 0):min(b, len(parts))])[:190]
    hit_ids = [j for j, p in enumerate(parts) if privacy_context.SENSITIVE.search(p.text)]
    bio_ids = [j for j, p in enumerate(parts) if privacy_context.PROFILE.search(p.text)]
    out = [region(i-1, i+2), region(0, 3)]
    if hit_ids:
        j = min(hit_ids, key=lambda j: abs(i-j))
        out.append(region(j-1, j+2))
    if bio_ids:
        j = min(bio_ids, key=lambda j: abs(i-j))
        out.append(region(j-1, j+2))
    if len(parts) > 4:
        out.append(region(len(parts)-3, len(parts)))
    return list(dict.fromkeys(out))


def run(reader=None, source=selected_rows, seed=SEED):
    files = (body_selection, privacy_context)
    algorithm_hashes = [hashlib.sha256(Path(f.__file__).read_bytes()).hexdigest() for f in files]
    rng = random.Random(seed)
    blocks = rng.sample(range((fineweb_pilot.POPULATION+31)//32), 16)
    offsets = [r for b in blocks for r in range(b*32, min((b+1)*32, fineweb_pilot.POPULATION))]
    pools = collections.defaultdict(list)
    result = collections.Counter()
    topic_counts = collections.defaultdict(collections.Counter)
    documents = {}
    for d, record in source(offsets, columns=("text",)):
        text = record["text"]
        parts, base = body_selection.evaluate_document(text)
        covered_before = set(range(len(parts))) - public_fragment_mask(parts, private_spans(text))
        covered_after = privacy_context.withheld_fragment_indices(text, parts)
        if not covered_after >= covered_before:
            raise ValueError("Context screen unexpectedly exposed baseline private fragments")
        incremental = covered_after - covered_before
        result["documents"] += 1
        result["new_withheld_documents"] += bool(incremental)
        result["whole_source_newly_withheld"] += bool(incremental) and len(covered_after) == len(parts)
        if not base["body"]:
            continue
        result["body_documents_before"] += 1
        if incremental:
            forbidden = {(parts[i].start, parts[i].end) for i in covered_after}
            _, adjusted = body_selection.evaluate_document(text, withheld_spans=forbidden)
            retained = adjusted["body"] & base["body"]
        else:
            retained = base["body"]
        result["body_documents_after"] += bool(retained)
        result["before"] += len(base["body"])
        result["retained"] += len(retained)
        result["direct_loss"] += len(base["body"] & incremental)
        result["neighbor_loss"] += len(base["body"] - retained - incremental)
        topic = any(privacy_context.SENSITIVE.search(p.text) or privacy_context.TREATMENT.search(p.text) for p in parts)
        documents[d] = parts
        for name, query in (("adult_or_reproduction", privacy_context.CYCLE),
                            ("health_or_illness", privacy_context.ILLNESS),
                            ("fiction_or_arts", privacy_context.FICTION),
                            ("public_office", privacy_context.PUBLIC_ROLE)):
            if any(query.search(p.text) for p in parts):
                topic_counts[name].update(documents_before=1, documents_after=int(bool(retained)),
                                          spans_before=len(base["body"]), spans_after=len(retained))
        for i in sorted(base["body"]):
            side = "retained" if i in retained else "removed"
            pools[side].append((d,i))
            if side == "retained" and topic:
                pools["retained_on_sensitive_topic_page"].append((d,i))
    if result["documents"] != len(offsets):
        raise ValueError("Missing source rows")
    # Reader requests and replies use a local process; only enums are aggregated.
    diagnostics = {}
    if reader:
        proc = subprocess.Popen([str(reader)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                text=True, encoding="utf8")
        try:
            for number, side in enumerate(("retained", "removed", "retained_on_sensitive_topic_page")):
                population = sorted(pools[side])
                items = random.Random(seed+number+1).sample(population, min(len(population), 32))
                labels = collections.Counter()
                for d, i in items:
                    proc.stdin.write(json.dumps({"snippets": snippets(documents[d], i)}, ensure_ascii=False) + "\n")
                    proc.stdin.flush()
                    label = json.loads(proc.stdout.readline())["evidence"]
                    if label not in {"realPrivateDisclosure", "genericInformation", "artisticOrOfficial",
                                     "ordinary", "ambiguous", "refused", "unavailable"}:
                        raise ValueError("Invalid categorical verdict")
                    labels[label] += 1
                diagnostics[side] = {"drawn": len(items), "documents": len({d for d, _ in items}), "labels": labels}
        finally:
            proc.stdin.close()
            proc.wait()
    if any(hashlib.sha256(Path(f.__file__).read_bytes()).hexdigest() != expected
           for f, expected in zip(files, algorithm_hashes)):
        raise ValueError("Algorithm changed during audit; replay under a single revision")
    return {"source_revision": fineweb_pilot.REVISION, "frame_seed": seed, "block_length": 32,
            "blocks": 16, "body_policy_sha256": algorithm_hashes[0],
            "privacy_policy_sha256": algorithm_hashes[1],
            "local_reader_sha256": hashlib.sha256(Path(__file__).with_name("label_privacy.swift").read_bytes()).hexdigest(),
            "counts": result, "document_topic_proxies": topic_counts, "pool_sizes": {k: len(v) for k,v in pools.items()},
            "local_model_diagnostics": diagnostics,
            "limitation": "Local-model labels and refusals are diagnostics, not human validation or privacy clearance. No suspected source-specific identifiers, coordinates or passages are retained."}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--local-reader", type=Path)
    parser.add_argument("--seed", type=int, default=SEED)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.write_text(json.dumps(run(args.local_reader, seed=args.seed), ensure_ascii=False, indent=2) + "\n")
