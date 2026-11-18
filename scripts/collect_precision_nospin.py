"""Run an archived precision collector with sleeping CPU workers between ONNX operators."""

import argparse
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache, partial
from pathlib import Path
import sys


def disable_spinning(model, directory):
    """Change only the two thread-pool wait settings on the validated model."""
    import onnxruntime as ort
    import projected_lm

    if type(model) is not projected_lm.ProjectedModel:
        raise ValueError("Expected the pinned projected language model")
    session = model.session
    options = session.get_session_options()
    if session.get_providers() != ["CPUExecutionProvider"] or (
        options.intra_op_num_threads, options.inter_op_num_threads
    ) != (2, 1):
        raise ValueError("Unexpected projected model CPU configuration")

    for pool in ("intra_op", "inter_op"):
        options.add_session_config_entry(f"session.{pool}.allow_spinning", "0")

    # The graph and tokenizer were checked by the archived loader. Rebuild the
    # session once at worker startup using that same archive's projection.
    graph = projected_lm.prepare_model(Path(directory) / "decoder_model_quantized.onnx")
    model.session = ort.InferenceSession(graph, options, providers=["CPUExecutionProvider"])


def activate_worker(rules_dir):
    """Install the execution option in the process that will load the model."""
    rules_dir = Path(rules_dir).resolve(strict=True)
    sys.path.insert(0, str(rules_dir))
    import collect_precision

    if Path(collect_precision.__file__).resolve() != rules_dir / "collect_precision.py":
        raise ValueError("The collector was imported from a different rules directory")
    original = collect_precision._chooser
    if getattr(original, "_sleeping_cpu_session", False):
        return collect_precision

    @lru_cache(maxsize=1)
    def choose_with_sleeping_workers(recipe_bytes, model_directory):
        policy = original(recipe_bytes, model_directory)
        disable_spinning(policy.fluency_screen.model, model_directory)
        return policy

    choose_with_sleeping_workers._sleeping_cpu_session = True
    collect_precision._chooser = choose_with_sleeping_workers
    return collect_precision


def main():
    parser = argparse.ArgumentParser(
        description=__doc__,
        usage="%(prog)s ARCHIVED_SCRIPTS BASE DESTINATION [collector options]",
    )
    parser.add_argument("archived_scripts", type=Path)
    parser.add_argument("collector_args", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    rules = args.archived_scripts.resolve(strict=True)
    collector = activate_worker(rules)
    # A spawn-based pool imports the archived collector in a fresh interpreter.
    # Its initializer applies the same option used in the single-worker path.
    collector.ProcessPoolExecutor = partial(
        ProcessPoolExecutor, initializer=activate_worker, initargs=(rules,)
    )
    sys.argv = [collector.__file__, *args.collector_args]
    collector.main()


if __name__ == "__main__":
    main()
