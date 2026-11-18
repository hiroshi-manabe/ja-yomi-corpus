"""Count expressive endings by register in the licensed BCCWJ core, without saving source text."""
import argparse
from collections import Counter, defaultdict
import hashlib
import io
from itertools import groupby
from pathlib import Path
from zipfile import ZipFile

from coverage_final import COLLOQUIAL_ENDINGS, FORM_PROBES, is_kanji
from kanji_pair_pilot import reconstruct_sample
import selection_manifest as manifest


def measure(path):
    probes = {name: FORM_PROBES["expressive_ending/" + name] for name in COLLOQUIAL_ENDINGS}
    by_register = defaultdict(Counter)
    sample_support = defaultdict(Counter)
    with ZipFile(path) as archive, archive.open("core_SUW.txt") as member:
        rows = (line.rstrip("\r\n").split("\t") for line in io.TextIOWrapper(member, encoding="utf-8"))
        for (register, sample_id), group in groupby(rows, key=lambda r: (r[0], r[1])):
            segments = []
            for row in group:
                if len(row) != 25:
                    raise ValueError("Expected the original 25-column core_SUW table")
                if row[9] == "B":
                    segments.append([])
                if segments:
                    segments[-1].append(row)
            counts = by_register[register]
            counts["samples"] += 1
            counts["sentences"] += len(segments)
            counts["interior_sentences"] += max(0, len(segments) - 2)
            observed = set()
            for i, words in enumerate(segments):
                text = reconstruct_sample(words)
                for name, pattern in probes.items():
                    if pattern.search(text):
                        counts[name] += 1
                        observed.add(name)
                        if any(is_kanji(c) for c in text):
                            counts["with_kanji/" + name] += 1
                        if (name == "hiragana_plus_length_mark_at_end" and text.lstrip().startswith(("〜", "～"))
                                and text.rstrip().endswith(("〜", "～"))):
                            counts["wave_mark_at_both_ends"] += 1
                        if 0 < i < len(segments) - 1:
                            counts["interior/" + name] += 1
            sample_support[register].update(observed)
    metrics = ["samples", "sentences", "interior_sentences", *probes, *("interior/" + n for n in probes),
               *("with_kanji/" + n for n in probes), "wave_mark_at_both_ends"]
    result = {}
    weighted = Counter()
    for name, counts in sorted(by_register.items()):
        weight = 0.5 if name in {"PN", "OW"} else 1
        result[name] = {"counts": {k: counts[k] for k in metrics}, "weight": weight,
                        "samples_with_ending": {k: sample_support[name][k] for k in probes}}
        weighted.update({k: counts[k] * weight for k in metrics if k != "samples"})
    return {"source_archive_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "samples": sum(c["samples"] for c in by_register.values()), "registers": result,
            "weighted": dict(weighted)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("core", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = measure(args.core)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    manifest._publish(args.output, manifest.canonical(report) + b"\n")
