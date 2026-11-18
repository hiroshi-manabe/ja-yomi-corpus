"""Compare katakana runs and the surface spellings of twenty in the preselection pilot."""

import argparse
import io
import json
import random
import re
import unicodedata
import zipfile
from collections import Counter
from itertools import groupby

import fineweb_pilot as pilot
import kanji_pair_pilot as kanji


CARRIERS = re.compile(r"[ァ-ヺヽヾーｦ-ﾟ\u3099\u309a]+")
KATAKANA = re.compile(r"[ァ-ヺヽヾー]+")
KATAKANA_LETTER = re.compile(r"[ァ-ヺ]")
KANJI_NUMERALS = "〇零一二三四五六七八九十百千万億兆壱弐参拾"
DIGITAL_TWENTY = re.compile(r"(?<![0-9０-９])[2２][0０](?![0-9０-９])")
LITERAL_SPELLINGS = ("二十", "二十歳", "二十才", "二十日", "二十年", "二十代", "二十人", "二十世紀",
                  "二〇", "二零", "廿", "廿歳", "二〇歳", "二零歳", "はたち", "ハタチ")


def katakana_runs(text):
    """Normalize width only within carriers. A middle dot breaks a run."""
    for carrier in CARRIERS.finditer(text):
        normalized = unicodedata.normalize("NFKC", carrier[0])
        for token in KATAKANA.findall(normalized):
            if len(token) >= 2 and KATAKANA_LETTER.search(token):
                yield token


def spelling_counts(text):
    """Count written substrings; a digit run equal to 20 has no adjacent digit."""
    counts = Counter({form: text.count(form) for form in LITERAL_SPELLINGS})
    for match in DIGITAL_TWENTY.finditer(text):
        counts["20"] += 1
        for suffix in ("歳", "才", "日", "年", "代", "人", "世紀"):
            if text.startswith(suffix, match.end()):
                counts["20" + suffix] += 1
    counts["二_ws_十"] = len(re.findall(r"二\s+十", text))
    counts["二十 followed by 1–9"] = len(re.findall(r"二十[一二三四五六七八九]", text))
    counts["二十 isolated from kanji numerals"] = len(re.findall(
        f"(?<![{KANJI_NUMERALS}])二十(?![{KANJI_NUMERALS}])", text))
    for suffix in ("日", "年"):
        counts["二十 to 二十九 + " + suffix] = len(re.findall(r"二十[一二三四五六七八九]?" + suffix, text))
    return +counts


class Frequencies:
    """Keep aggregate counts and source support, including the BCCWJ sample weights."""

    def __init__(self):
        self.counts = Counter()
        self.raw_counts = Counter()
        self.docs = Counter()
        self.max_doc = Counter()

    def add(self, local, weight=1):
        self.raw_counts.update(local)
        self.docs.update(local.keys())
        for term, count in local.items():
            weighted = weight * count
            self.counts[term] += weighted
            self.max_doc[term] = max(self.max_doc[term], weighted)

    def result(self):
        return {"counts": self.counts, "raw_counts": self.raw_counts, "docs": self.docs,
                "max_doc": self.max_doc}


def run_result(table):
    result = table.result()
    result["total"] = sum(table.counts.values())
    return result


def profile_core(path):
    runs, written, normalized = Frequencies(), Frequencies(), Frequencies()
    by_register = {}
    with zipfile.ZipFile(path) as archive, archive.open("core_SUW.txt") as member:
        rows = (line.rstrip("\r\n").split("\t") for line in io.TextIOWrapper(member, encoding="utf-8"))
        for (register, _), group in groupby(rows, key=lambda row: (row[0], row[1])):
            sample = list(group)
            surface = kanji.reconstruct_sample(sample)
            orth = kanji.reconstruct_sample(sample, start_column=5, text_column=22)
            weight = 0.5 if register in {"PN", "OW"} else 1
            local_written = spelling_counts(surface)
            runs.add(Counter(katakana_runs(surface)), weight)
            written.add(local_written, weight)
            normalized.add(spelling_counts(orth), weight)
            by_register.setdefault(register, Counter()).update(local_written)
    return {"kana": run_result(runs), "numerals": written.result(),
            "normalized_numerals": normalized.result(), "register_number_counts": by_register}


def profile_web(records):
    raw_runs, filtered_runs, written, filtered_written = (Frequencies() for _ in range(4))
    for _, row in records:
        text = row["text"]
        written.add(spelling_counts(text))
        raw_runs.add(Counter(katakana_runs(text)))
        retained_runs = Counter()
        retained_numbers = Counter()
        for fragment, line, marks in pilot.flagged_candidates(text):
            if kanji.passes_targeted_filter(fragment, line, marks):
                retained_runs.update(katakana_runs(fragment))
                retained_numbers.update(spelling_counts(fragment))
        filtered_runs.add(retained_runs)
        filtered_written.add(retained_numbers)
    return {"raw": run_result(raw_runs), "targeted": run_result(filtered_runs),
            "raw_numerals": written.result(), "targeted_numerals": filtered_written.result()}


def contrasts(web, core, positive):
    gaps = {}
    higher = web if positive else core
    for term in web["counts"].keys() | core["counts"].keys():
        if higher["docs"][term] < 10 or 4 * higher["max_doc"][term] > higher["counts"][term]:
            continue
        gap = web["counts"][term] / web["total"] - core["counts"][term] / core["total"]
        if (gap > 0 and positive) or (gap < 0 and not positive):
            gaps[term] = abs(gap)
    top = sorted(gaps, key=lambda term: (-gaps[term], term))[:10]
    return [{"run": term, "web_per_10000": round(10000 * web["counts"][term] / web["total"], 2),
             "core_per_10000": round(10000 * core["counts"][term] / core["total"], 2),
             "web_documents": web["docs"][term], "core_excerpts": core["docs"][term]} for term in top]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bccwj-core", required=True, help="2011 core_SUW.zip used in the balance pilot")
    args = parser.parse_args()
    offsets = random.Random(pilot.SEED).sample(range(pilot.POPULATION), pilot.SAMPLE_SIZE)
    core = profile_core(args.bccwj_core)
    web = profile_web(pilot.viewer_rows(offsets))
    summary = {"revision": pilot.REVISION, "seed": pilot.SEED, "unicode": unicodedata.unidata_version,
               "katakana_run_totals": {k: v["total"] for k, v in
                                       (("core", core["kana"]), ("raw", web["raw"]), ("targeted", web["targeted"]))},
               "web_higher": contrasts(web["targeted"], core["kana"], True),
               "core_higher": contrasts(web["targeted"], core["kana"], False),
               "core_original_numbers": core["numerals"], "core_normalized_numbers": core["normalized_numerals"],
               "core_numbers_by_register": core["register_number_counts"],
               "web_raw_numbers": web["raw_numerals"], "web_targeted_numbers": web["targeted_numerals"]}
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
