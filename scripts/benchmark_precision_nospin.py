"""Compare two sleeping/default CPU workers on eight fully reviewed public sources."""

import argparse
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
import hashlib
import json
import multiprocessing
from pathlib import Path
import sys
import time

from collect_precision_nospin import activate_worker


# Whole sources approved in the project's reviewed supplements. The mix includes
# model acceptances and rejections with between two and nine adjacency pairs.
ROWS = (382957546, 204661051, 132262170, 80102276, 371274504, 260737208, 122054674, 15495282)
DOCS = Path(__file__).resolve().parents[1] / "docs"


def public_inputs(model_directory):
    from tokenizers import Tokenizer
    import fluency_gate
    from source_snapshot import selected_rows

    approved = {}
    for name in ("genre-supplements.json", "qualified-topic-supplements.json", "spelling-supplements.json"):
        for entry in json.loads((DOCS / name).read_bytes())["entries"]:
            if entry["whole_source_review"] == "accepted":
                approved[entry["row"]] = entry["whole_source_sha256"]
    tokenizer = Tokenizer.from_file(str(model_directory / "tokenizer.json"))

    def fetch(row):
        [(returned, record)] = selected_rows((row,), columns=("text",))
        text = record["text"]
        if returned != row or hashlib.sha256(text.encode()).hexdigest() != approved[row]:
            raise ValueError("Source differs from the reviewed page")
        return fluency_gate.context_pairs(fluency_gate.candidate_lines(text), tokenizer)

    with ThreadPoolExecutor(max_workers=3) as pool:
        cases = list(pool.map(fetch, ROWS))
    if any(len(case) < 2 for case in cases):
        raise ValueError("A reviewed input no longer reaches language-model scoring")
    return cases


def initialize(mode, rules, policy, directory, barrier):
    global WORKER_MODEL, START
    if mode == "sleep":
        collector = activate_worker(rules)
    else:
        sys.path.insert(0, str(rules))
        import collect_precision as collector
    if Path(collector.__file__).resolve() != rules / "collect_precision.py":
        raise ValueError("Benchmark did not load the archived collector")
    WORKER_MODEL = collector._chooser(policy, directory).fluency_screen.model
    configured = WORKER_MODEL.session.get_session_options()
    if (configured.intra_op_num_threads, configured.inter_op_num_threads) != (2, 1):
        raise ValueError("Unexpected projected model thread counts")
    if mode == "sleep" and any(configured.get_session_config_entry(f"session.{p}.allow_spinning") != "0"
                               for p in ("intra_op", "inter_op")):
        raise ValueError("The spawned worker did not apply its sleep settings")
    START = barrier


def evaluate(cases):
    import numpy as np
    import fluency_gate

    def score(case):
        sequences, starts, widths = [], [], []
        for true_prefix, other_prefix, center in case:
            for prefix in (true_prefix, other_prefix):
                sequences.append([WORKER_MODEL.bos] + prefix + center)
                starts.append(len(prefix))
                widths.append(min(8, len(center)))
        return WORKER_MODEL.losses_at(sequences, starts, widths)

    score(cases[0][:1])
    START.wait(timeout=120)
    wall_start, cpu_start = time.perf_counter(), time.process_time()
    scores = [score(case) for case in cases]
    wall, cpu = time.perf_counter() - wall_start, time.process_time() - cpu_start
    medians = [float(np.median([float((v[i + 1] - v[i]).mean()) for i in range(0, len(v), 2)])) for v in scores]
    flat = np.concatenate([loss for v in scores for loss in v])
    if not np.isfinite(flat).all():
        raise ValueError("Projected model returned a non-finite loss")
    return wall, cpu, flat.tobytes(), medians, [fluency_gate.decision(m) for m in medians]


def compare(rules, policy_path, directory):
    rules, directory = rules.resolve(), directory.resolve()
    sys.path.insert(0, str(rules))
    import selection_manifest
    import source_snapshot

    settings = json.loads(policy_path.read_bytes())
    policy = selection_manifest.canonical(settings)
    cases = public_inputs(directory)
    spawn = multiprocessing.get_context("spawn")
    reference = None
    rounds = []
    # Alternate which setting runs first under the machine's concurrent load.
    for cycle in range(3):
        for mode in (("default", "sleep") if cycle % 2 == 0 else ("sleep", "default")):
            barrier = spawn.Barrier(2)
            with ProcessPoolExecutor(max_workers=2, mp_context=spawn, initializer=initialize,
                                     initargs=(mode, rules, policy, directory, barrier)) as pool:
                output = list(pool.map(evaluate, [cases[::2], cases[1::2]]))
            results = [(losses, medians, votes) for _, _, losses, medians, votes in output]
            if reference is None:
                reference = results
            if reference != results:
                raise ValueError("Token loss bytes, medians or source decisions differ")
            rounds.append({"mode": mode, "wall_seconds": max(o[0] for o in output),
                           "worker_cpu_seconds": sum(o[1] for o in output)})
    return {"source": source_snapshot.REVISION, "policy_sha256": hashlib.sha256(policy).hexdigest(),
            "pages_per_round": len(cases), "workers": 2, "sequence_batch_size": 3,
            "losses_per_round": sum(len(item[0]) // 4 for item in reference),
            "flags_per_round": sum(sum(item[2]) for item in reference), "exact_parity": True, "rounds": rounds}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archived_scripts", type=Path)
    parser.add_argument("policy", type=Path, help="The already initialized precision policy JSON")
    parser.add_argument("model_directory", type=Path)
    args = parser.parse_args()
    print(json.dumps(compare(args.archived_scripts, args.policy, args.model_directory), indent=2))
