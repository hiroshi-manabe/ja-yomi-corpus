"""Compare selected and rejected registers on an independently drawn all-shard frame."""

import argparse
import bisect
import concurrent.futures
import hashlib
import io
import json
import random
import re
import sqlite3
import sys
import zipfile
import zlib
from collections import Counter, defaultdict
from dataclasses import dataclass
from itertools import groupby
from pathlib import Path
from urllib.parse import urlsplit

import collect_selection
import compare_selection
import source_snapshot as source
from selection_manifest import text_digest
from privacy_screen import private_spans, public_fragment_mask
import body_selection

FRAME_SEED = 20261119431
DRAW_SEED = 20261119432
PER_SHARD = 24


def sample_shard(shard):
    rng = random.Random(f"register-audit-v1:{FRAME_SEED}:{source.REVISION}:{shard.number}")
    production = collect_selection.frame_groups(shard, 2026111917, 64)
    survey = set(collect_selection.frame_groups(shard, 2026111917, 1000000))
    groups = sorted(set(production) - survey)
    if not groups:
        raise ValueError("No independent production group in this shard")
    excluded = set().union(*compare_selection.frames())
    with source.open_shard(shard, read_ahead=0) as reader:
        group = reader.groups[rng.choice(groups)]
        eligible = [
            row for row in range(group.first_row, group.first_row + group.rows) if row not in excluded
        ]
        chosen = set(rng.sample(eligible, min(len(eligible), PER_SHARD)))
        records = {
            row: record for row, record in reader.rows(group.number, columns=("text", "url")) if row in chosen
        }
    if set(records) != chosen:
        raise ValueError("Missing selected source rows")
    return shard.number, group.number, records


def fetch(workers=4):
    records = {}
    groups = []
    shards = source.shards()
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        for number, group, rows in pool.map(sample_shard, shards):
            groups.append(group)
            records.update(rows)
            if (number + 1) % 25 == 0:
                print(
                    f"Loaded {number + 1}/{len(shards)} shards",
                    file=sys.stderr,
                    flush=True,
                )
    return groups, records


# These are search cues only. A context judgment decides the reading of each witness.
TOPICS = {
    "dialogue": r"「[^」]{3,}」|[「『](?:そう|うん|ねえ|もし|それ|何)|だよね|じゃん[。！？!?]|なんだよ|ですよね",
    "adult": r"性生活|セックスレス|性教育|性行為|性的同意|避妊具|性交痛|エロティカ|官能小説|アダルト業界|成人向け作品|性の悩み|ラブホテル",
    "technical": r"コンパイル|インストール|データベース|関数|プログラム|ソースコード|ファームウェア|スクリプト|ライブラリ|電気回路|手順",
    "commercial": r"価格|販売|通販|ご注文|商品|購入|ご利用料金",
    "fiction": r"小説|短編|物語|登場人物|作中|シナリオ|作品中|フィクション|童話|物語の|連載中",
    "public_affairs": r"国会|議会|委員会|自治体|行政|政策|予算案|財政|条例|首相|政府|国連|選挙",
    "news": r"取材|記者|報道|会見|と発表した|と発表しました|と明らかにした",
    "qa": r"教えてください|教えて下さい|教えていただ|質問なのですが|ご質問|回答します|ご回答|質問者|ベストアンサー",
    "informal": r"あたし|わたし|僕は|わたしは|だよね|なんですけど|じゃん|ってさ|わけですよ|笑\)|（笑）|ｗｗ",
}
TOPICS = {k: re.compile(v) for k, v in TOPICS.items()}
FORMS = {
    "one_person": r"(?<![0-9０-９])[1１]人",
    "kana_laugh": r"[（(]笑[）)]",
    "internet_w": r"(?:[ｗw]{2,}|[ｗw][。！？!?]|[。！？!?][ｗw])",
    "kana_sex": r"(?<![ァ-ヺヽヾーｦ-ﾟ])セックス(?![ァ-ヺヽヾーｦ-ﾟ])",
    "married_woman": r"人妻",
    "mature_woman": r"熟女",
    "computer_api": r"(?<![A-Za-z0-9_])API(?![A-Za-z0-9_])",
    "nominal_iteration": r"々",
    "colloquial_jan": r"じゃん",
    "place_name_lexeme_or_boundary": r"県名",
    "七五三": r"七五三",
}
FORMS = {k: re.compile(v) for k, v in FORMS.items()}
METHODS = ("strict", "c01", "body", "body_strict", "v3")
QUALITY_PANEL = (
    "control_c01",
    "c01",
    "body_strict",
    "control_body_strict",
    "control_v3",
    "v3",
)
REVIEW_N = 44


def name_of_site(host):
    host = host.lower().rstrip(".")
    parts = host.split(".")
    suffix = ".".join(parts[-2:])
    grouped_suffixes = {
        "co.jp",
        "or.jp",
        "ne.jp",
        "go.jp",
        "lg.jp",
        "ac.jp",
        "ed.jp",
        "gr.jp",
        "co.uk",
        "com.au",
        "co.nz",
        "com.br",
        "co.kr",
        "com.cn",
        "com.tw",
        "org.uk",
        "ac.uk",
    }
    return ".".join(parts[-3:] if suffix in grouped_suffixes else parts[-2:])


def rank(row, j, salt):
    return hashlib.blake2b(f"{DRAW_SEED}:{salt}:{row}:{j}".encode(), digest_size=12).digest()


@dataclass
class Doc:
    parts: list
    public: set
    methods: dict
    site: str
    host: str
    shard: int
    source: str


def build(records):
    docs = {}
    catalog = source.shards()
    ends = [s.first_row + s.rows for s in catalog]
    for row, data in records.items():
        original = data["text"]
        parts, old = compare_selection.evaluate_row(data)
        public = public_fragment_mask(parts, private_spans(original))
        holes = {(p.start, p.end) for j, p in enumerate(parts) if j not in public}
        body_parts, body = body_selection.evaluate_document(original, withheld_spans=holes)
        if [(p.start, p.end) for p in parts] != [(p.start, p.end) for p in body_parts]:
            raise ValueError("Fragment specifications differ")
        methods = {"strict": sorted(old["strict"])}
        by_start = {p.start: j for j, p in enumerate(parts)}
        for name, mask in [
            ("c01", old["keyword_screened"]),
            ("body", body["body"]),
            ("body_strict", body["body_strict"]),
        ]:
            positions = [(parts[j].start, parts[j].end) for j in sorted(mask)]
            methods[name] = [
                by_start[start]
                for start, end in collect_selection._cap_spans(
                    row, positions, 3, collect_selection.SAMPLE_SEED
                )
            ]
        host = (urlsplit(data["url"]).hostname or "").lower()
        docs[row] = Doc(
            parts,
            public,
            methods,
            name_of_site(host),
            host,
            bisect.bisect_right(ends, row),
            original,
        )
    by_shard = defaultdict(list)
    for row, doc in docs.items():
        by_shard[doc.shard].append(row)
    for rows in by_shard.values():
        strict = sorted(
            ((row, j) for row in rows for j in docs[row].methods["strict"]),
            key=lambda c: rank(*c, "control"),
        )
        for name in ("c01", "body", "body_strict"):
            control = "control_" + name
            count = sum(len(docs[row].methods[name]) for row in rows)
            if count > len(strict):
                raise ValueError("Matched-volume baseline is smaller than selection")
            selected = defaultdict(list)
            for row, j in strict[:count]:
                selected[row].append(j)
            for row in rows:
                docs[row].methods[control] = sorted(selected[row])
    add_v3(docs)
    add_length_arms(docs)
    return docs


def add_v3(docs):
    import body_recovery

    by_shard = defaultdict(list)
    for row, d in docs.items():
        parts, masks = body_recovery.evaluate_document(d.source)
        if [(p.start, p.end) for p in parts] != [(p.start, p.end) for p in d.parts]:
            raise ValueError("Recovery fragment specifications differ")
        by_start = {p.start: j for j, p in enumerate(parts)}
        spans = [(parts[j].start, parts[j].end) for j in sorted(masks["final"])]
        d.methods["v3"] = [
            by_start[start]
            for start, end in collect_selection._cap_spans(row, spans, 3, collect_selection.SAMPLE_SEED)
        ]
        for route in (
            "core",
            "recovery_dialogue",
            "recovery_technical",
            "recovery_informal",
        ):
            d.methods["v3_" + route] = sorted(masks[route])
        by_shard[d.shard].append(row)
    for rows in by_shard.values():
        strict = sorted(
            ((row, j) for row in rows for j in docs[row].methods["strict"]),
            key=lambda c: rank(*c, "control"),
        )
        count = sum(len(docs[row].methods["v3"]) for row in rows)
        if count > len(strict):
            raise ValueError("Matched-volume control too small")
        kept = defaultdict(list)
        for row, j in strict[:count]:
            kept[row].append(j)
        for row in rows:
            docs[row].methods["control_v3"] = sorted(kept[row])


def panel(docs):
    fields = defaultdict(set)
    for method in QUALITY_PANEL:
        available = [(row, j) for row, doc in docs.items() for j in doc.methods[method]]
        for key in sorted(available, key=lambda c: rank(*c, "context"))[:REVIEW_N]:
            fields[key].add(method)
    return sorted(fields, key=lambda c: rank(*c, "blind")), fields


def compact(s, n=95):
    return s if len(s) <= n else s[: n * 2 // 3] + "…" + s[-n // 3 :]


def context(doc, j):
    return [compact(doc.parts[k].text, 70 if k != j else 150) for k in range(j - 1, j + 2) if k in doc.public]


def approved_coordinate(doc, row, j, reason):
    p = doc.parts[j]
    if j not in doc.public:
        raise ValueError("Private span cannot be a witness")
    return {
        "row": row,
        "start": p.start,
        "end": p.end,
        "digest": text_digest(p.text).hex(),
        "reason": reason,
        "source_site": doc.site,
        "methods": [k for k in METHODS if j in doc.methods[k]],
    }


BCCWJ_N = 8
REGISTERS = ("PB", "PM", "PN", "OW", "OC", "OY")


def bccwj_panel(path):
    from kanji_pair_pilot import reconstruct_sample

    def read():
        with zipfile.ZipFile(path) as archive, archive.open("core_SUW.txt") as stream:
            for line in io.TextIOWrapper(stream, encoding="utf-8"):
                yield line.rstrip("\r\n").split("\t")

    counts = Counter(r[0] for r in read() if r[9] == "B")
    chosen = {
        reg: set(random.Random(f"{DRAW_SEED}:core:{reg}").sample(range(counts[reg]), BCCWJ_N))
        for reg in REGISTERS
    }
    offsets = Counter()
    sample = []
    for (reg, sample_id), rows in groupby(read(), key=lambda r: (r[0], r[1])):
        pieces = []
        for r in rows:
            if r[9] == "B":
                pieces.append([])
            if pieces:
                pieces[-1].append(r)
        for i in range(len(pieces)):
            n = offsets[reg] + i
            if n in chosen[reg]:
                context = [reconstruct_sample(item) for item in pieces[max(0, i - 1) : i + 2]]
                # Source text stays transient. Do not display potentially private contexts.
                sample.append((reg, n, context if not private_spans("".join(context)) else []))
        offsets[reg] += len(pieces)
    if offsets != counts or len(sample) != BCCWJ_N * len(REGISTERS):
        raise ValueError("BCCWJ frame reconstruction failed")
    sample.sort(
        key=lambda item: hashlib.sha256(f"{DRAW_SEED}:blindcore:{item[0]}:{item[1]}".encode()).digest()
    )
    return counts, sample


# Suppress questionable contexts from the reading panel. Their positions count as
# withheld observations. Challenge witnesses additionally require a context review.
TOPIC_RISK = re.compile(
    r"レイプ|強姦|性被害|性加害|逮捕|容疑|虐待|自殺|自害|前科|性癖|罹患|うつ病|闘病|不妊治療|不登校|性行為をした|中出し|調教|盗撮|エロ動画|陵辱|無修正|児童ポルノ"
)
EXPLICIT_PRIVATE = re.compile(
    r"(?:小学生|中学生|女子高生|少女|息子|娘|父親|母親|お父さん|お母さん).{0,45}(?:セックス|性交|性的|エロ|性欲)|(?:セックス|性交|性的|エロ|性欲).{0,45}(?:小学生|中学生|女子高生|少女|娘|息子)"
)
CONTACT_LINE = re.compile(r"(?:[0-9]{2,4}[-－][0-9]{2,4}[-－][0-9]{3,4}|[\w.+-]+@[\w.-]+\.[A-Za-z]{2,})")


def safe_context(doc, j):
    p = doc.parts[j]
    vicinity = doc.source[max(0, p.start - 160) : p.end + 160]
    return not (
        TOPIC_RISK.search(vicinity) or EXPLICIT_PRIVATE.search(vicinity) or CONTACT_LINE.search(vicinity)
    )


def show(docs, keys, first, last):
    for pos in range(first, min(last, len(keys))):
        r, j = keys[pos]
        d = docs[r]
        if not safe_context(d, j):
            print(pos, "[withheld]")
            continue
        before = compact(d.parts[j - 1].text, 34) if j - 1 in d.public else ""
        after = compact(d.parts[j + 1].text, 34) if j + 1 in d.public else ""
        print(pos, before, "|", compact(d.parts[j].text, 85), "|", after)


def search(docs, term, *, method="body_strict", limit=12):
    by_site = {}
    for r, d in docs.items():
        matches = [
            j for j in d.methods[method] if TOPICS[term].search(d.parts[j].text) and safe_context(d, j)
        ]
        if not matches:
            continue
        for j in matches:
            entry = (rank(r, j, "witness"), r, j)
            if d.site not in by_site or entry < by_site[d.site]:
                by_site[d.site] = entry
    return [(r, j) for _, r, j in sorted(by_site.values())[:limit]]


LENGTHS = (35, 50, 80)
QUALITY_PANEL += tuple(f"{prefix}v3_max{n}" for n in LENGTHS for prefix in ("", "matched_"))


def add_length_arms(docs):
    by_shard = defaultdict(list)
    for row, doc in docs.items():
        by_shard[doc.shard].append(row)
    for rows in by_shard.values():
        universe = sorted(
            ((r, j) for r in rows for j in docs[r].methods["v3"]),
            key=lambda c: rank(*c, "length-control"),
        )
        for limit in LENGTHS:
            name = f"v3_max{limit}"
            for r in rows:
                doc = docs[r]
                doc.methods[name] = doc.methods["v3"] if len(doc.parts) <= limit else []
            volume = sum(len(docs[r].methods[name]) for r in rows)
            keep = defaultdict(list)
            for r, j in universe[:volume]:
                keep[r].append(j)
            for r in rows:
                docs[r].methods["matched_" + name] = sorted(keep[r])


FICTION_HOST = re.compile("kakuyomu|novel|narou|alphapolis|syosetu|estar|novema")
QA_HOST = re.compile("oshiete|detail.chiebukuro|teratail|okwave|stackoverflow|lineq")
EXTRA_ADULT = re.compile(
    "官能小説|官能文学|ノクターンノベルズ|ムーンライトノベルズ|成人向け小説|18禁小説|成人小説|Ｒ１８小説|R-?18小説"
)


def supplementary_search(workers, *, expanded=False):
    from fineweb_pilot import POPULATION

    seed, width, count = (20261119459, 1250, 64) if expanded else (20261119449, 500, 48)
    blocks = random.Random(seed).sample(range(POPULATION // width), count)
    omit = set().union(*compare_selection.frames())

    def check(block):
        matches = {}
        ids = [r for r in range(block * width, (block + 1) * width) if r not in omit]
        counts = Counter()
        for r, data in source.selected_rows(ids, columns=("text", "url")):
            host = urlsplit(data["url"]).hostname or ""
            in_whitepaper_directory = expanded and re.search(r"hakusho|whitepaper|white_paper", data["url"], re.I)
            gov = host.endswith(".go.jp") and bool("白書" in data["text"] or in_whitepaper_directory)
            adult = bool(
                EXTRA_ADULT.search(data["text"]) or host.startswith(("novel18.", "nocturne.", "moonlight."))
            )
            if gov or adult:
                matches[r] = data
                counts["white_paper_search"] += gov
                counts["adult_fiction_search"] += adult
        return counts, matches, len(ids)

    result = Counter()
    found = {}
    total = 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        for counts, matches, n in pool.map(check, blocks):
            result.update(counts)
            found.update(matches)
            total += n
    return {
        "seed": seed,
        "width": width,
        "ordered_blocks": blocks,
        "documents": total,
        "page_search_hits": dict(result),
    }, found


def frame_digest(keys, docs):
    h = hashlib.sha256()
    for r, j in keys:
        p = docs[r].parts[j]
        h.update(f"{r}:{p.start}:{p.end}:".encode() + text_digest(p.text))
    return h.hexdigest()


def policy_stats(docs, method):
    by_site = Counter()
    doc_count = 0
    forms = defaultdict(lambda: [0, set(), set()])
    publishers = defaultdict(lambda: [0, set(), set()])
    for r, d in docs.items():
        selected = d.methods[method]
        if not selected:
            continue
        doc_count += 1
        by_site[d.site] += len(selected)
        for label, cue in [
            ("fiction_host", FICTION_HOST.search(d.host)),
            ("qa_host", QA_HOST.search(d.host)),
            ("gov_host", d.host.endswith(".go.jp")),
            (
                "gov_host_and_white_paper",
                d.host.endswith(".go.jp") and "白書" in d.source,
            ),
        ]:
            if cue:
                publ = publishers[label]
                publ[0] += len(selected)
                publ[1].add(r)
                publ[2].add(d.site)
        for j in selected:
            for label, rx in FORMS.items():
                if rx.search(d.parts[j].text):
                    v = forms[label]
                    v[0] += 1
                    v[1].add(r)
                    v[2].add(d.site)

    def support(values, key):
        v = values[key]
        return {"spans": v[0], "documents": len(v[1]), "sites": len(v[2])}

    spans = sum(by_site.values())
    return {
        "spans": spans,
        "documents": doc_count,
        "sites": len(by_site),
        "top_site_spans": max(by_site.values(), default=0),
        "top10_site_spans": sum(v for k, v in by_site.most_common(10)),
        "written_forms": {k: support(forms, k) for k in FORMS},
        "host_search": {
            k: support(publishers, k)
            for k in ("fiction_host", "qa_host", "gov_host", "gov_host_and_white_paper")
        },
    }


def spelling_support(docs):
    methods = ["v3"] + [f"{prefix}v3_max{n}" for n in LENGTHS for prefix in ("", "matched_")]
    support = {m: [Counter(), Counter(), Counter()] for m in methods}
    for doc in docs.values():
        local = {j: compare_selection.spellings(doc.parts[j].text) for j in doc.methods["v3"]}
        for m in methods:
            keep = doc.methods[m]
            for family in range(3):
                support[m][family].update(set().union(*(local[j][family] for j in keep)))
    out = {}
    for m in methods:
        out[m] = {}
        for k, name in enumerate(("kanji", "kanji_pair", "katakana_run")):
            base = support["v3"][k]
            interest = {s for s, n in base.items() if n >= 3}
            dst = support[m][k]
            out[m][name] = {
                "all_types": len(dst),
                "v3_types_with_at_least_3_docs": len(interest),
                "such_types_missing": len(interest.difference(dst)),
                **(
                    {"missing_types": sorted(interest.difference(dst))}
                    if len(interest.difference(dst)) <= 20
                    else {}
                ),
            }
    return out


def randomized_length_controls(docs, repeats=64):
    """Repeated equal-volume draws within shard. Preserve correlations between lengths."""
    groups = defaultdict(list)
    volumes = defaultdict(Counter)
    base_support = [Counter(), Counter(), Counter()]
    for r, d in docs.items():
        local = [set(), set(), set()]
        for j in d.methods["v3"]:
            types = compare_selection.spellings(d.parts[j].text)
            for combined, value in zip(local, types):
                combined.update(value)
            groups[d.shard].append(
                (r, d.site, types, bool(FICTION_HOST.search(d.host)), bool(QA_HOST.search(d.host)))
            )
        for counter, value in zip(base_support, local):
            counter.update(value)
        for n in LENGTHS:
            volumes[d.shard][n] += len(d.methods[f"v3_max{n}"])
    supported = [{s for s, n in c.items() if n >= 3} for c in base_support]
    draws = {n: defaultdict(list) for n in LENGTHS}
    for rep in range(repeats):
        by_length = {n: [] for n in LENGTHS}
        for shard, values in groups.items():
            indices = list(range(len(values)))
            random.Random(f"{DRAW_SEED}:length-control:{rep}:{shard}").shuffle(indices)
            for n in LENGTHS:
                by_length[n].extend(values[i] for i in indices[: volumes[shard][n]])
        for n, kept in by_length.items():
            result = draws[n]
            result["documents"].append(len({e[0] for e in kept}))
            result["sites"].append(len({e[1] for e in kept}))
            result["fiction_host_spans"].append(sum(e[3] for e in kept))
            result["qa_host_spans"].append(sum(e[4] for e in kept))
            for f, key in enumerate(("kanji", "kanji_pair", "katakana_run")):
                present = set().union(*(e[2][f] for e in kept))
                result[key + "_supported_types_missing"].append(len(supported[f] - present))

    def percentiles(values):
        values = sorted(values)
        return [values[round((len(values) - 1) * p)] for p in (0.025, 0.5, 0.975)]

    return {
        "repeats": repeats,
        "quantiles": [0.025, 0.5, 0.975],
        "by_length": {n: {k: percentiles(v) for k, v in measures.items()} for n, measures in draws.items()},
    }


def label_counts(method, keys, fields, labels, docs):
    quality = Counter()
    form = Counter()
    subj = Counter()
    sites = defaultdict(set)
    for k, code in zip(keys, labels, strict=True):
        if method not in fields[k]:
            continue
        q, f, tags = code[0], code[1], code[2:]
        quality[q] += 1
        if q != "+":
            continue
        form[f] += 1
        sites[f].add(docs[k[0]].site)
        for t in tags:
            subj[t] += 1
            sites[t].add(docs[k[0]].site)
    return {
        "panel": sum(quality.values()),
        "quality": dict(quality),
        "intact_forms": dict(form),
        "intact_subjects": dict(subj),
        "intact_sites_per_label": {k: len(v) for k, v in sorted(sites.items())},
    }


def core_reference(counts, sampled, codes):
    form = Counter()
    tags = Counter()
    weighted = {}
    calibration = defaultdict(Counter)
    for reg in REGISTERS:
        weighted[reg] = counts[reg] * (0.5 if reg in ("PN", "OW") else 1)
    for (reg, n, ctx), code in zip(sampled, codes, strict=True):
        w = weighted[reg] / BCCWJ_N
        form[code[0]] += w
        tags.update({s: w for s in code[1:]})
        calibration[reg][code[0]] += 1
    total = sum(weighted.values())

    def pct(frequencies):
        return {k: round(100 * v / total, 2) for k, v in sorted(frequencies.items())}

    return {
        "sample_starts": dict(counts),
        "weighted_starts": weighted,
        "reference_register_pct": pct(weighted),
        "context_sample_per_register": BCCWJ_N,
        "sampled_forms_per_register": calibration,
        "estimated_form_pct": pct(form),
        "estimated_subject_pct": pct(tags),
    }


def check_witnesses(docs, entries, frame):
    from privacy_context import withheld_fragment_indices

    for e in entries:
        if e["frame"] != frame:
            continue
        d = docs[e["row"]]
        j = next(
            (j for j, p in enumerate(d.parts) if (p.start, p.end) == (e["start"], e["end"])),
            None,
        )
        if j is None or not safe_context(d, j) or j in withheld_fragment_indices(d.source, d.parts):
            raise ValueError("A reviewed witness is absent or withheld")
        actual = approved_coordinate(d, e["row"], j, e["reason"])
        if any(actual[k] != e[k] for k in ("digest", "source_site", "methods")):
            raise ValueError("A reviewed source or policy has changed")


def summarize(groups, docs, core, labels, secondary):
    keys, fields = panel(docs)
    check_witnesses(docs, labels["witnesses"], "primary")
    expected = labels.get("web_panel_sha256")
    digest = frame_digest(keys, docs)
    if expected and expected != digest:
        raise ValueError("Blind panel differs from the reviewed version")
    routes = {}
    for k in ("core", "recovery_informal", "recovery_dialogue", "recovery_technical"):
        m = "v3_" + k
        pool = [(r, j) for r, d in docs.items() for j in d.methods[m]]
        routes[k] = {
            "spans": len(pool),
            "documents": len({r for r, j in pool}),
            "sites": len({docs[r].site for r, j in pool}),
            "v3_capped": sum(j in docs[r].methods["v3"] for r, j in pool),
            "v3_max50": sum(j in docs[r].methods["v3_max50"] for r, j in pool),
        }
    methods = ["strict", "body", "control_body", *QUALITY_PANEL]
    return {
        "revision": source.REVISION,
        "frame_seed": FRAME_SEED,
        "review_seed": DRAW_SEED,
        "rows_per_shard": PER_SHARD,
        "row_groups_by_shard": groups,
        "documents": len(docs),
        "shards": len(groups),
        "distinct_blind_contexts": len(keys),
        "panel_sha256": digest,
        "rule_sha256": {
            name: hashlib.sha256(Path(__file__).with_name(name).read_bytes()).hexdigest()
            for name in (
                "passage_methods.py",
                "body_selection.py",
                "body_coherence.py",
                "body_recovery.py",
                "privacy_screen.py",
                "privacy_context.py",
                "keyword_risk.py",
                "spun_text.py",
            )
        },
        "bccwj_reference": core_reference(*core, labels["bccwj_context_labels"]),
        "volume_and_forms": {m: policy_stats(docs, m) for m in dict.fromkeys(methods)},
        "contextual_reviews": {
            m: label_counts(m, keys, fields, labels["web_blind_context_labels"], docs) for m in QUALITY_PANEL
        },
        "length_spelling_support": spelling_support(docs),
        "v3_routes": routes,
        "random_length_controls": randomized_length_controls(docs),
        "supplementary_search": secondary,
    }


def check_candidate(directory, groups, docs):
    """Verify already committed candidate-01 groups, without changing the running selection."""
    import selection_manifest as manifest

    raw = json.loads((directory / "policy.json").read_bytes())
    policy = hashlib.sha256(manifest.canonical(raw)).hexdigest()
    if (
        raw.get("method") != "keyword_screened"
        or raw.get("document_cap", {}).get("limit") != 3
        or raw.get("document_cap", {}).get("seed") != collect_selection.SAMPLE_SEED
    ):
        raise ValueError("Expected the audited candidate-01 policy")
    by_shard = defaultdict(list)
    for r, d in docs.items():
        by_shard[d.shard].append(r)
    checked = []
    documents = spans = 0
    for shard in source.shards():
        m = manifest.ShardManifest(directory, shard, policy, readonly=True)
        if not m.path.exists():
            continue
        try:
            with m:
                row = m.db.execute(
                    "SELECT first_row,rows,disposition,selections,digest,spans FROM groups WHERE group_id=?",
                    (groups[shard.number],),
                ).fetchone()
        except sqlite3.OperationalError as exc:
            if "no such table" in str(exc):
                continue
            raise
        if row is None:
            continue
        first, n, state, count, digest, compressed = row
        dat = zlib.decompress(compressed)
        if state != "assessed" or hashlib.sha256(dat).digest() != digest:
            raise ValueError("Invalid committed production group")
        group = source.Group(groups[shard.number], first, n)
        entries = list(manifest._ordered(group, manifest._decode(group, dat)))
        if len(entries) != count:
            raise ValueError("Wrong committed production count")
        rows = set(by_shard[shard.number])
        actual = {(e.row, e.start, e.end, e.digest) for e in entries if e.row in rows}
        expected = {
            (r, d.parts[j].start, d.parts[j].end, text_digest(d.parts[j].text))
            for r in rows
            for d in [docs[r]]
            for j in d.methods["c01"]
        }
        if actual != expected:
            raise ValueError("Audited policy disagrees with the committed production manifest")
        checked.append(shard.number)
        documents += len(rows)
        spans += len(expected)
    return {
        "policy_sha256": policy,
        "checked_shards": checked,
        "checked_documents": documents,
        "matching_spans": spans,
    }


def verify_witnesses(entries, *, whole_source=False):
    from passage_methods import source_fragments
    from privacy_context import withheld_fragment_indices

    by_row = defaultdict(list)
    for witness in entries:
        by_row[witness["row"]].append(witness)
    verified = 0
    for row, data in source.selected_rows(by_row, columns=("text", "url")):
        parts = list(source_fragments(data["text"]))
        hidden = withheld_fragment_indices(data["text"], parts)
        coords = {(p.start, p.end): j for j, p in enumerate(parts)}
        site = name_of_site(urlsplit(data["url"]).hostname)
        if whole_source:
            import source_qualification
            document_sha = hashlib.sha256(data["text"].encode()).hexdigest()
            site_sha = hashlib.sha256(site.encode()).hexdigest()
            qualified = source_qualification.qualifies_source(data["text"])
        for witness in by_row[row]:
            if whole_source and (
                hidden or witness["whole_source_review"] != "accepted" or not witness["whole_source_purpose"].strip()
                or document_sha != witness["whole_source_sha256"] or site_sha != witness["source_site_sha256"]
                or qualified is not witness["automatic_source_qualified"]
            ):
                raise ValueError("Whole-source review or gate outcome differs")
            j = coords.get((witness["start"], witness["end"]))
            if (
                j is None
                or j in hidden
                or text_digest(parts[j].text).hex() != witness["digest"]
                or (not whole_source and site != witness["source_site"])
            ):
                raise ValueError("Witness failed the source, site or privacy recheck")
            verified += 1
    if verified != len(entries):
        raise ValueError("Pinned source did not return every witness")
    return verified


def verify_supplements(data):
    import privacy_context
    import source_qualification
    rules = data["whole_source_review_rules"]
    if (data["revision"] != source.REVISION
            or rules["privacy_sha256"] != hashlib.sha256(Path(privacy_context.__file__).read_bytes()).hexdigest()
            or rules["qualification_sha256"] != hashlib.sha256(Path(source_qualification.__file__).read_bytes()).hexdigest()):
        raise ValueError("Supplement review rules or source revision differ")
    return verify_witnesses(data["entries"], whole_source=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bccwj-core", type=Path)
    parser.add_argument("--labels", type=Path)
    parser.add_argument("--verify-supplements", type=Path, metavar="JSON",
                        help="Replay approved source-wide supplement reviews and both automatic screens")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument(
        "--candidate-directory",
        type=Path,
        help="Optionally compare available real candidate-01 checkpoints",
    )
    parser.add_argument("--include-supplementary-search", action="store_true")
    parser.add_argument("--expanded-supplementary-search", action="store_true",
                        help="Replay only the separate 64-block search and print aggregate hit counts")
    parser.add_argument(
        "--verify-witnesses",
        action="store_true",
        help="Only fetch and verify publicly reviewed witness coordinates, sites and digests",
    )
    parser.add_argument(
        "--display-panel",
        metavar="START:END",
        help="Print transient source contexts for selected blind positions",
    )
    args = parser.parse_args()
    if args.workers < 1:
        parser.error("Worker count must be positive")
    if args.expanded_supplementary_search:
        aggregate, _ = supplementary_search(args.workers, expanded=True)
        print(json.dumps(aggregate))
        return
    if args.verify_supplements:
        print(json.dumps({"verified_supplements": verify_supplements(json.loads(args.verify_supplements.read_bytes()))}))
        return
    if not args.labels:
        parser.error("--labels is required for register labels or witness verification")
    labels = json.loads(args.labels.read_bytes())
    if args.verify_witnesses:
        print(json.dumps({"verified_witnesses": verify_witnesses(labels["witnesses"])}))
        return
    if not args.display_panel and (not args.bccwj_core or not args.output):
        parser.error("--bccwj-core and --output are required to produce aggregate results")
    groups, raw = fetch(args.workers)
    docs = build(raw)
    if args.display_panel:
        start, end = (int(v) for v in args.display_panel.split(":"))
        if not 0 <= start < end:
            parser.error("Expected a nonnegative half-open panel range")
        selected, _ = panel(docs)
        for pos in range(start, min(end, len(selected))):
            if labels["web_blind_context_labels"][pos].startswith("!"):
                print(pos, "[withheld]")
            else:
                show(docs, selected, pos, pos + 1)
        return
    core = bccwj_panel(args.bccwj_core)
    secondary = None
    if args.include_supplementary_search:
        secondary, extra = supplementary_search(args.workers)
        secondary["overlap_with_primary_rows"] = len(
            set(raw).intersection(
                r for b in secondary["ordered_blocks"] for r in range(b * 500, (b + 1) * 500)
            )
        )
        check_witnesses(build(extra), labels["witnesses"], "supplement")
    report = summarize(groups, docs, core, labels, secondary)
    if args.candidate_directory:
        report["production_crosscheck"] = check_candidate(args.candidate_directory, groups, docs)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")


if __name__ == "__main__":
    main()
