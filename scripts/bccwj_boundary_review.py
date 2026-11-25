"""Apply reviewed title boundaries to the private, kana-enriched BCCWJ Core."""

import argparse
from bisect import bisect_right
from collections import Counter
import gzip
from io import TextIOWrapper
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from bccwj_benchmark_shortlist import write_record
from yomi_segmentation import checked_units

# Record key, start of 市長 in source characters, and any preceding surface/kana.
MAYOR_TITLES = {
    ("OY03_00345", 210): (5, "安来", "ヤスギ"),
    ("PB47_00014", 21100): (38, "", ""),
    ("PN1e_00002", 10610): (41, "留萌", "ルモイ"),
    ("PN1e_00011", 140): (6, "", ""),
    ("PN3d_00007", 11310): (15, "勝山", "カツヤマ"),
    ("PN3d_00016", 9110): (21, "", ""),
    ("PN3g_00016", 9650): (1, "両", "リョウ"),
    ("PN4a_00024", 12200): (0, "", ""),
}


def apply_mayor_title(record, start, prefix, prefix_kana):
    text = record["text"]
    left, end = start - len(prefix), start + 2
    if left < 0 or text[left:end] != prefix + "市長":
        raise ValueError("Reviewed 市長 surface changed")
    units = record["b_units"]
    first = next((i for i, unit in enumerate(units) if unit[0] == left), None)
    if first is None:
        raise ValueError("Reviewed 市長 start is outside the original unit boundaries")
    before = units[first:first + 2]
    if before != [[left, start + 1, prefix + "市"], [start + 1, end, "長"]]:
        raise ValueError("Reviewed 市長 boundaries changed")
    after = ([[left, start, prefix]] if prefix else []) + [[start, end, "市長"]]
    revised = units[:first] + after + units[first + 2:]
    checked_units(text, revised)
    readings = record["active_readings"]
    if prefix:
        revised_readings = []
        splits = 0
        for reading in readings:
            a, b = reading["span"]
            if a < start < b:
                if [a, b] != [left, start + 1] or reading["reading"] != prefix_kana + "シ":
                    raise ValueError("Reviewed 市 reading changed")
                revised_readings.extend((
                    dict(reading, span=[left, start], reading=prefix_kana, adjudication="reviewed_mayor_title"),
                    dict(reading, span=[start, start + 1], reading="シ", adjudication="reviewed_mayor_title"),
                ))
                splits += 1
            else:
                revised_readings.append(reading)
        if splits != 1:
            raise ValueError("Expected one reviewed place or prefix reading to split")
        readings = revised_readings
    starts = [unit[0] for unit in revised]
    for reading in readings:
        a, b = reading["span"]
        i = bisect_right(starts, a) - 1
        if i < 0 or not a < b <= revised[i][1]:
            raise ValueError("An active reading crosses a reviewed unit boundary")
    return dict(record, b_units=revised, active_readings=readings,
                boundary_review=[*record.get("boundary_review", []),
                                 dict(span=[start, end], previous_units=before, reason="reviewed_mayor_title")])


def rebuild(source, output):
    if output.exists():
        raise FileExistsError(output)
    remaining = dict(MAYOR_TITLES)
    counts = Counter()
    with TemporaryDirectory(dir=output.parent) as scratch:
        staged = Path(scratch) / output.name
        with (gzip.open(source, "rt", encoding="utf-8") as records,
              staged.open("wb") as raw,
              gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0, compresslevel=3) as compressed,
              TextIOWrapper(compressed, encoding="utf-8", newline="\n") as target):
            for line in records:
                record = json.loads(line)
                key = record["sample"], record["original_start"]
                if key in MAYOR_TITLES:
                    record = apply_mayor_title(record, *remaining.pop(key))
                    write_record(target, record)
                    counts["mayor_title_corrections"] += 1
                else:
                    target.write(line)
                counts["blocks"] += 1
        if remaining:
            raise ValueError("The training source is missing reviewed BCCWJ records")
        staged.rename(output)
    return counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    print(json.dumps(rebuild(args.source, args.output)))


if __name__ == "__main__":
    main()
