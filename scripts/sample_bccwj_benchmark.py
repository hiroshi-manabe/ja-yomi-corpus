"""Draw the local 7,000-sentence benchmark subset across registers and excerpts."""
import argparse
from collections import Counter, defaultdict
import gzip
import hashlib
import json
import os
from pathlib import Path
import random
import re
import tempfile

from bccwj_benchmark_alignment import KANJI
from bccwj_benchmark_shortlist import unresolved

QUOTAS = {"PB": 1400, "PM": 1400, "PN": 1300, "OW": 400, "OC": 1400, "OY": 1100}
LABELS = {"PB": "Books", "PM": "Magazines", "PN": "Newspapers", "OW": "White papers",
          "OC": "Yahoo! Chiebukuro", "OY": "Yahoo! blogs"}
SEED = 20261119
CAP = 20
PREVIEW_LOCATIONS = {"PB": ("PB33_00037", 21760), "PN": ("PN1c_00007", 9240)}

BENCHMARK_SKIPS = {
    ("OC12_02732", 10): "Clear substitution error in written kana and kanji",
    ("OY03_04233", 260): "Malformed inflection",
    ("OY14_02403", 1810): "Written form conflicts with the source reading",
    ("OY14_06486", 23260): "Malformed adjective inflection",
    ("OY15_07177", 210): "Unclear wording in the source",
    ("OY15_07844", 500): "Clear substitution error in written kanji",
}


def occurrence(record):
    return record["sample"], record["original_start"]


def replace_skipped(rows, grouped, register):
    chosen = {occurrence(record) for record in rows}
    contribution = Counter(record["sample"] for record in rows)
    output = []
    replaced = []
    for record in rows:
        key = occurrence(record)
        if key not in BENCHMARK_SKIPS:
            output.append(record)
            continue
        contribution[record["sample"]] -= 1
        excerpts = sorted(grouped, key=lambda sample: (sample != record["sample"], contribution[sample], sample))
        for sample in excerpts:
            if contribution[sample] >= CAP:
                continue
            options = [item for item in grouped[sample]
                       if occurrence(item) not in chosen and occurrence(item) not in BENCHMARK_SKIPS]
            if options:
                replacement = random.Random(f"{SEED}:{register}:skip:{key}").choice(options)
                break
        else:
            raise ValueError(f"No replacement in register {register}")
        chosen.add(occurrence(replacement))
        output.append(replacement)
        contribution[replacement["sample"]] += 1
        replaced.append({"skipped": key, "replacement": occurrence(replacement), "reason": BENCHMARK_SKIPS[key]})
    return output, replaced


def draw(groups, count, rng):
    pools = [rows.copy() for _, rows in sorted(groups.items())]
    for pool in pools:
        rng.shuffle(pool)
    selected = []
    for depth in range(CAP):
        rng.shuffle(pools)
        for pool in pools:
            if depth < len(pool):
                selected.append(pool[depth])
                if len(selected) == count:
                    return selected
    raise ValueError("Register quota cannot be filled under the excerpt cap")


def inline_readings(record):
    text = record["text"]
    offset = 0
    parts = []
    for item in record["active_readings"]:
        a, b = item["span"]
        surface = text[a:b]
        if item["reading"] and (KANJI.search(surface) or item.get("adjudication") == "kaomoji"):
            parts.extend((text[offset:a], surface, "〔", item["reading"], "〕"))
            offset = b
    parts.append(text[offset:])
    return "".join(parts)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("shortlist", type=Path)
    parser.add_argument("output", type=Path, help="Existing private directory with no prior outputs")
    args = parser.parse_args()
    grouped = defaultdict(lambda: defaultdict(list))
    with gzip.open(args.shortlist, "rt", encoding="utf-8") as source:
        for line in source:
            r = json.loads(line)
            grouped[r["register"]][r["sample"]].append(r)
    selected = []
    breakdown = {}
    examples = []
    replacements = []
    for register, quota in QUOTAS.items():
        rows = draw(grouped[register], quota, random.Random(f"{SEED}:{register}"))
        rows, register_replacements = replace_skipped(rows, grouped[register], register)
        replacements.extend(register_replacements)
        selected.extend(rows)
        contribution = Counter(r["sample"] for r in rows)
        breakdown[register] = {"sentences": len(rows), "source_excerpts": len(contribution),
                               "largest_excerpt_contribution": max(contribution.values())}
        if max(contribution.values()) > CAP:
            raise ValueError("Source excerpt cap exceeded")
        readable = [r for r in rows if 18 <= len(r["text"].strip()) <= 55 and r["text"].endswith("。")
                    and not r["review"] and not r.get("final_reading_decisions")]
        location = PREVIEW_LOCATIONS.get(register)
        if location:
            example = next(r for r in readable if (r["sample"], r["original_start"]) == location)
        else:
            example = random.Random(f"{SEED}:example:{register}").choice(readable)
        examples.append((register, example))
    if any(occurrence(r) in BENCHMARK_SKIPS for r in selected) or len({r["text"] for r in selected}) != sum(QUOTAS.values()) or any(unresolved(r) for r in selected):
        raise ValueError("Selected text is duplicated or contains unresolved readings")
    random.Random(SEED).shuffle(selected)
    names = ("bccwj-7000.jsonl.gz", "bccwj-7000-summary.json", "bccwj-7000-examples.md")
    with tempfile.TemporaryDirectory(dir=args.output) as directory:
        folder = Path(directory)
        with gzip.open(folder/names[0], "wt", encoding="utf-8") as stream:
            for r in selected:
                print(json.dumps(r, ensure_ascii=False, separators=(",", ":")), file=stream)
        summary = {"seed": SEED, "excerpt_cap": CAP, "total": len(selected), "registers": breakdown,
                   "benchmark_skip_replacements": replacements,
                   "ordered_sample_sha256": hashlib.sha256("\n".join(
                       f"{r['sample']}:{r['original_start']}" for r in selected
                   ).encode()).hexdigest()}
        (folder/names[1]).write_text(json.dumps(summary, indent=2)+"\n", encoding="utf-8")
        lines = ["# BCCWJ benchmark draw", "", "One selected sentence per register. Readings appear in 〔brackets〕.", ""]
        for register, r in examples:
            safe = re.sub(r"([<>&*_\x60\\[\]])", r"\\\1", inline_readings(r).replace("\n", " "))
            lines.extend((f"## {LABELS[register]}", "", safe, ""))
        (folder/names[2]).write_text("\n".join(lines), encoding="utf-8")
        for name in names:
            if (args.output/name).exists():
                raise FileExistsError(name)
        for name in names:
            (folder/name).chmod(0o600)
            os.link(folder/name,args.output/name)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
