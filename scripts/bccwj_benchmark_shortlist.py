"""Apply final local adjudications, then emit reading-complete benchmark candidates."""
import argparse
from collections import Counter, defaultdict
from contextlib import ExitStack
import gzip
import hashlib
import json
import os
from pathlib import Path
import tempfile

from bccwj_benchmark_alignment import KANJI, TERMINAL
from bccwj_manual_cleanup import patch, reading


def unresolved(record):
    text = record["text"]
    return [row for row in record["active_readings"]
            if not row["reading"] and not row.get("status") and KANJI.search(text[slice(*row["span"])])]


def apply_decisions(record, decisions):
    text = record["text"]
    units = [{"span": [a,b]} for a,b,_ in record["b_units"]]
    active = record["active_readings"]
    edits = []
    for surface, kana in decisions:
        if text.count(surface) != 1:
            raise ValueError(f"Ambiguous reviewed span in {record['sample']} / {record['original_start']}")
        a = text.index(surface)
        b = a+len(surface)
        sources = [i for i, row in enumerate(record["readings"])
                   if row["span"][0] < b and a < row["span"][1]]
        units = patch(units,a,b,[{"span": [a,b]}])
        status = "intentionally_unannotated_reviewed" if kana == "-" else None
        active = patch(active,a,b,[reading(a,b,kana if not status else None,sources,
                                           "final_visual_review",status=status)])
        edits.append({"span": [a,b], "reading": kana if not status else None, "status": status})
    record["b_units"] = [[a,b,text[a:b]] for u in units for a,b in [u["span"]]]
    record["active_readings"] = active
    record["final_reading_decisions"] = edits


def write_record(stream, record):
    print(json.dumps(record, ensure_ascii=False, separators=(",",":")), file=stream)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("decisions", type=Path)
    parser.add_argument("output_directory", type=Path)
    args = parser.parse_args()
    decisions = defaultdict(list)
    for line in args.decisions.read_text().splitlines():
        sample, start, surface, result = line.split("\t")
        decisions[sample,int(start)].append((surface,result))

    names = ("core", "candidates", "excluded")
    counts = Counter()
    registers = defaultdict(Counter)
    unique = set()
    with tempfile.TemporaryDirectory(dir=args.output_directory) as tmp:
        scratch = Path(tmp)
        with ExitStack() as stack:
            outputs = {name: stack.enter_context(gzip.open(scratch/name,"wt",compresslevel=3))
                       for name in names}
            with gzip.open(args.input,"rt") as source:
                for line in source:
                    record = json.loads(line)
                    text = record["text"]
                    reg = registers[record["register"]]
                    counts["blocks"] += 1
                    key = record["sample"], record["original_start"]
                    corrections = decisions.pop(key, [])
                    if corrections:
                        if not unresolved(record):
                            raise ValueError("Final decisions must refer to a block with pending readings")
                        apply_decisions(record, corrections)
                        counts["final_decisions"] += len(corrections)
                    missing = unresolved(record)
                    if missing:
                        counts["unreadable_blocks"] += 1
                        counts["unreadable_spans"] += len(missing)
                        reg["unreadable_blocks"] += 1
                        write_record(outputs["excluded"], {"sample": key[0], "start": key[1],
                                     "text": text, "unresolved_spans": [r["span"] for r in missing]})
                    record["benchmark_excluded_for_readings"] = bool(missing)
                    write_record(outputs["core"], record)
                    if (missing or record["sentence_start"] != "B" or not TERMINAL.search(text)
                            or not any(r["reading"] and KANJI.search(text[slice(*r["span"])])
                                       for r in record["active_readings"])):
                        continue
                    reg["eligible_before_dedup"] += 1
                    digest = hashlib.sha256(text.encode()).digest()
                    if digest in unique:
                        continue
                    unique.add(digest)
                    reg["eligible_unique"] += 1
                    write_record(outputs["candidates"], record)
        if decisions:
            raise ValueError("Some final decisions did not match the converted corpus")
        for name in names:
            if (args.output_directory/f"{name}.jsonl.gz").exists():
                raise FileExistsError(name)
        for name in names:
            (scratch/name).chmod(0o600)
            os.link(scratch/name,args.output_directory/f"{name}.jsonl.gz")
    print(json.dumps({"counts": dict(counts), "registers": registers,
                      "eligible_unique": len(unique)}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
