"""Apply reviewed lexical boundaries to the private, kana-enriched BCCWJ Core."""

import argparse
from bisect import bisect_right
from collections import Counter
import gzip
from io import TextIOWrapper
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from bccwj_benchmark_shortlist import unresolved, write_record
from bccwj_manual_cleanup import MIXED
from yomi_hybrid import blocks
from yomi_segmentation import checked_units, sudachi_b, sudachi_b_lexicon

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


# Reviewed reading splits across typography or historical spelling. Empty
# values leave intervening punctuation and spaces without a reading.
REVIEWED_B_KANA = {
    ("西（武）", "セイブ"): ("セイ", "", "ブ", ""),
    ("日（本", "ニッポン"): ("ニッ", "", "ポン"),
    ("中（日）", "チュウニチ"): ("チュウ", "", "ニチ", ""),
    ("（阪）神", "ハンシン"): ("", "ハン", "", "シン"),
    ("「言」葉", "コトバ"): ("", "コト", "", "バ"),
    ("目" + "　" * 8 + "次", "モクジ"): ("モク",) + ("",) * 8 + ("ジ",),
    ("宗　派", "シュウハ"): ("シュウ", "", "ハ"),
    ("本　尊", "ホンゾン"): ("ホン", "", "ゾン"),
    ("開　基", "カイキ"): ("カイ", "", "キ"),
    ("東　京", "トウキョウ"): ("トウ", "", "キョウ"),
    ("八　重", "ヤエ"): ("ヤ", "", "エ"),
    ("馬　単", "ウマタン"): ("ウマ", "", "タン"),
    ("京　都", "キョウト"): ("キョウ", "", "ト"),
    ("新　潟", "ニイガタ"): ("ニイ", "", "ガタ"),
    ("先々月", "センセンゲツ"): ("センセン", "ゲツ"),
    ("弔」う", "トムラウ"): ("トムラ", "", "ウ"),
    ("張りきつ", "ハリキッ"): ("ハリ", "キッ"),
    ("巡」っ", "メグッ"): ("メグ", "", "ッ"),
    ("溢れ出」し", "アフレダシ"): ("アフレダ", "", "シ"),
}


def align_readings(record, units, token_kana, counts):
    """Keep readings inside the revised units, with evidence for any split."""
    ends = [end for _, end, _ in units]
    aligned, prior = [], []
    for reading in record["active_readings"]:
        start, end = reading["span"]
        first, last = bisect_right(ends, start), bisect_right(ends, end - 1)
        if first == last:
            aligned.append(reading)
            continue
        prior.append(reading)
        spans = [(max(a, start), min(b, end)) for a, b, _ in units[first:last + 1]]
        kana = [token_kana.get(span) for span in spans]
        origin = "dictionary_b_alignment"
        supported = all(kana) and "".join(kana) == reading["reading"]
        key = record["text"][start:end], reading["reading"]
        if supported:
            counts["exact_kana_splits"] += 1
        elif key in REVIEWED_B_KANA:
            kana = REVIEWED_B_KANA[key]
            if len(kana) != len(spans) or "".join(kana) != reading["reading"]:
                raise ValueError("Reviewed B kana boundaries changed")
            supported = True
            origin = "reviewed_b_alignment"
            counts["reviewed_kana_splits"] += 1
        elif reading["reading"]:
            counts["kana_splits_for_review"] += 1
        for i, (a, b) in enumerate(spans):
            aligned.append(dict(reading, span=[a, b], reading=(kana[i] or None) if supported else None,
                                adjudication=origin, review=not supported and not reading.get("status")))
    return aligned, prior


def restore_dictionary_b(record, tokenize, is_b_unit, counts):
    text = record["text"]
    tokens = [m for m in tokenize(text) if m.begin() != m.end()]
    raw = [(m.begin(), m.end(), m.surface()) for m in tokens]
    stored = [tuple(unit) for unit in record["b_units"]]
    if raw != stored:
        counts["blocks_with_existing_boundary_edits"] += 1
    preserved = [r["span"] for r in record.get("numeric_unit_merges", ())]
    preserved.extend((a, b) for a, b, _ in record.get("original_sudachi_units_at_policy_splits", ()))
    preserved.extend(r["span"] for r in record.get("manual_cleanup_edits", ())
                     if "kaomoji" in r["methods"])

    units, review = [], []
    for expected, current in blocks(text, raw, stored):
        if expected != current:
            counts["existing_boundary_edits"] += 1
            start, end = current[0][0], current[-1][1]
            new_units = [u for u in current if u not in expected]
            if (any(a < end and start < b for a, b in preserved)
                    or MIXED.fullmatch(text[start:end]) and text[end-1] in "十百千万億兆円"):
                counts["boundary_policy_regions"] += 1
            elif not all(is_b_unit(u[2]) for u in new_units):
                review.append(dict(span=[start, end], previous_units=current, reason="restore_dictionary_b"))
                counts["restored_regions"] += 1
                current = expected
            else:
                counts["dictionary_attested_regions"] += 1
        units.extend(current)

    # 業者 is an attested B unit. Join the two suffixes where they are
    # separate, leaving existing words like 販売業 and 事業者 intact.
    if "業者" in text and is_b_unit("業者"):
        kana = {tuple(r["span"]): r["reading"] for r in record["active_readings"]}
        for i in range(len(units) - 2, -1, -1):
            left, right = units[i:i + 2]
            if (left[2], right[2]) == ("業", "者") and (kana.get(left[:2]), kana.get(right[:2])) == ("ギョウ", "シャ"):
                start, end = left[0], right[1]
                units[i:i + 2] = [(start, end, "業者")]
                review.append(dict(span=[start, end], previous_units=[left, right], reason="reviewed_gyosha"))
                counts["gyosha_joins"] += 1
    if not review:
        return record
    checked_units(text, units)
    token_kana = {(m.begin(), m.end()): m.reading_form() for m in tokens}
    readings, prior = align_readings(record, units, token_kana, counts)
    counts["changed_blocks"] += 1
    result = dict(record, b_units=units, active_readings=readings,
                  boundary_review=[*record.get("boundary_review", []), *sorted(review, key=lambda r: r["span"])])
    if prior:
        result["pre_b_alignment_readings"] = prior
        result["benchmark_excluded_for_readings"] = bool(unresolved(result))
    return result


def rebuild(source, output, *, office_titles=False, align_b=False):
    if output.exists():
        raise FileExistsError(output)
    titles = OFFICE_TITLES if office_titles else MAYOR_TITLES
    remaining = {} if align_b else dict(titles)
    if align_b:
        tokenize, is_b_unit = sudachi_b(), sudachi_b_lexicon()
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
                if align_b:
                    revised = restore_dictionary_b(record, tokenize, is_b_unit, counts)
                    if revised is not record:
                        write_record(target, revised)
                    else:
                        target.write(line)
                elif key in titles:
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
        staged.chmod(0o600)
        staged.rename(output)
    return counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--office-titles", action="store_true",
                        help="apply the 部長 and 局長 review to the mayor-reviewed snapshot")
    mode.add_argument("--align-b", action="store_true", help="audit the title-reviewed snapshot against Sudachi B")
    args = parser.parse_args()
    print(json.dumps(rebuild(args.source, args.output, office_titles=args.office_titles, align_b=args.align_b)))


if __name__ == "__main__":
    main()
