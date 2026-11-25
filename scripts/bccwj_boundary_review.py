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


# Context-reviewed joins keyed by Core record. Each entry identifies the start
# and surface of the recorded unit immediately before 長. Keep preceding
# standalone modifiers separate and join already grouped department names
# with 長.
# 国防部｜長官 and 文教部｜長官 are deliberately absent.
OFFICE_TITLES = {
    ("OC05_00002", 10): ((15, "特捜部"),),
    ("OW6X_00013", 6190): ((27, "部"),),
    ("OW6X_00039", 53690): ((14, "事務局"),),
    ("OW6X_00040", 27650): ((51, "部"),),
    ("OW6X_00072", 7090): ((27, "事務局"),),
    ("OW6X_00073", 62520): ((41, "郵便局"),),
    ("OW6X_00117", 22310): ((29, "部"),),
    ("OW6X_00117", 23030): ((6, "部"),),
    ("OW6X_00117", 27660): ((42, "部"),),
    ("OY14_11630", 7020): ((12, "事務局"),),
    ("PB39_00010", 8970): ((1, "部"),),
    ("PB44_00050", 42230): ((13, "経理部"),),
    ("PB47_00014", 19940): ((16, "局"),),
    ("PB47_00014", 85580): ((25, "事務局"),),
    ("PB56_00007", 11320): ((16, "部"),),
    ("PB56_00007", 18260): ((20, "部"),),
    ("PB56_00007", 22040): ((13, "部"),),
    ("PB56_00007", 22350): ((5, "部"),),
    ("PB56_00007", 41000): ((9, "部"),),
    ("PM13_00014", 10280): ((21, "部"),),
    ("PM21_00167", 23570): ((11, "部"),),
    ("PM31_00101", 16860): ((16, "部"),),
    ("PM31_00101", 57760): ((14, "部"),),
    ("PM31_00101", 66930): ((43, "事務局"),),
    ("PM31_00267", 2100): ((11, "部"),),
    ("PM31_00303", 20920): ((10, "部"),),
    ("PM31_00349", 36480): ((20, "部"),),
    ("PM31_00349", 39130): ((22, "書記局"),),
    ("PM41_00230", 19360): ((28, "人事部"), (33, "経理部")),
    ("PM41_00304", 7460): ((41, "局"),),
    ("PM41_00304", 8530): ((5, "局"),),
    ("PN1a_00005", 19070): ((18, "事務局"),),
    ("PN1a_00006", 7940): ((13, "局"),),
    ("PN1a_00008", 420): ((63, "部"),),
    ("PN1b_00005", 9790): ((0, "事務局"),),
    ("PN1b_00018", 21220): ((11, "局"),),
    ("PN1c_00012", 43380): ((86, "局"),),
    ("PN1c_00018", 6450): ((15, "局"),),
    ("PN1e_00002", 1430): ((15, "総務部"),),
    ("PN1e_00002", 4240): ((44, "部"),),
    ("PN1e_00018", 5390): ((9, "事務局"),),
    ("PN2b_00005", 5620): ((1, "郵便局"),),
    ("PN2b_00005", 14010): ((3, "郵政局"), (28, "郵便局")),
    ("PN2b_00011", 25170): ((29, "局"),),
    ("PN2c_00011", 21200): ((37, "部"),),
    ("PN2c_00015", 9620): ((9, "営業部"),),
    ("PN2d_00010", 11190): ((34, "事務局"),),
    ("PN2d_00012", 14290): ((17, "支局"),),
    ("PN2e_00002", 3760): ((21, "局"),),
    ("PN2e_00012", 6010): ((18, "局"),),
    ("PN2e_00013", 10160): ((21, "営業部"),),
    ("PN2f_00006", 3170): ((56, "部"),),
    ("PN2f_00012", 15750): ((105, "部"),),
    ("PN2f_00014", 2070): ((21, "部"),),
    ("PN2g_00015", 8830): ((21, "事務局"),),
    ("PN2g_00015", 9740): ((7, "事務局"),),
    ("PN3a_00013", 120): ((2, "部"),),
    ("PN3a_00024", 15320): ((22, "部"),),
    ("PN3b_00012", 10650): ((8, "総務部"),),
    ("PN3c_00008", 10490): ((58, "部"),),
    ("PN3c_00009", 3420): ((23, "部"),),
    ("PN3d_00002", 6320): ((8, "局"),),
    ("PN3d_00004", 900): ((20, "局"),),
    ("PN3d_00004", 23310): ((6, "局"),),
    ("PN3d_00005", 13600): ((17, "郵便局"),),
    ("PN3g_00009", 390): ((12, "報道局"),),
    ("PN4b_00008", 2570): ((27, "部"),),
    ("PN4c_00011", 3300): ((15, "局"),),
    ("PN4c_00011", 7550): ((3, "局"),),
    ("PN4e_00008", 14380): ((18, "事務局"),),
    ("PN4e_00015", 6650): ((23, "企画部"),),
    ("PN4f_00001", 4590): ((29, "総務部"), (41, "部")),
    ("PN4f_00019", 4140): ((4, "事務局"),),
    ("PN4f_00019", 4480): ((34, "事務局"),),
    ("PN4f_00019", 5630): ((15, "事務局"),),
    ("PN4f_00019", 6430): ((23, "事務局"),),
    ("PN4f_00019", 7170): ((7, "事務局"),),
    ("PN4f_00019", 8270): ((10, "事務局"),),
    ("PN4g_00002", 4240): ((36, "制作部"),),
    ("PN4g_00013", 6580): ((1, "事務局"),),
    ("PN5b_00003", 4150): ((15, "人事部"),),
    ("PN5b_00003", 6400): ((14, "人事部"),),
    ("PN5b_00009", 2520): ((19, "事業部"),),
    ("PN5b_00015", 7170): ((11, "部"),),
    ("PN5b_00015", 7300): ((17, "部"),),
    ("PN5b_00015", 13740): ((14, "部"),),
    ("PN5c_00003", 10410): ((5, "事務局"),),
    ("PN5c_00003", 11480): ((86, "事務局"),),
    ("PN5c_00013", 5260): ((15, "部"),),
    ("PN5c_00019", 8380): ((53, "企画部"),),
    ("PN5f_00019", 10120): ((14, "部"),),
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


def apply_office_titles(record, titles):
    text = record["text"]
    units = record["b_units"].copy()
    starts = {start: index for index, (start, _, _) in enumerate(units)}
    review = []
    # Work backwards so that replacing a pair preserves earlier indices.
    for start, left in reversed(titles):
        middle, end = start + len(left), start + len(left) + 1
        index = starts.get(start)
        before = [[start, middle, left], [middle, end, "長"]]
        if index is None or units[index:index + 2] != before or text[start:end] != left + "長":
            raise ValueError("Reviewed office title boundaries or surface changed")
        units[index:index + 2] = [[start, end, left + "長"]]
        review.append(dict(span=[start, end], previous_units=before, reason="reviewed_office_title"))
    checked_units(text, units)
    return dict(record, b_units=units,
                boundary_review=[*record.get("boundary_review", []), *reversed(review)])


def rebuild(source, output, *, office_titles=False):
    if output.exists():
        raise FileExistsError(output)
    titles = OFFICE_TITLES if office_titles else MAYOR_TITLES
    remaining = dict(titles)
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
                if key in titles:
                    entries = remaining.pop(key)
                    if office_titles:
                        record = apply_office_titles(record, entries)
                        counts["office_title_corrections"] += len(entries)
                    else:
                        record = apply_mayor_title(record, *entries)
                        counts["mayor_title_corrections"] += 1
                    write_record(target, record)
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
    parser.add_argument("--office-titles", action="store_true",
                        help="apply the 部長 and 局長 review to the mayor-reviewed snapshot")
    args = parser.parse_args()
    print(json.dumps(rebuild(args.source, args.output, office_titles=args.office_titles)))


if __name__ == "__main__":
    main()
