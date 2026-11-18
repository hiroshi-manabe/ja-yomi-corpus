"""Measure how many independent sources support reference spellings in the saved selection."""

import argparse
import gzip
import hashlib
import io
import json
import re
import zipfile
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from itertools import groupby
from pathlib import Path
from urllib.parse import urlsplit

import fineweb_pilot
import kana_balance
import kanji_pair_pilot
import register_audit
import selection_manifest as manifest
import source_snapshot as source


FORM_PROBES = {**register_audit.FORMS,
               "erotic_literature": re.compile("官能小説|官能文学"),
               "adult_games": re.compile("エロゲー|成人向けゲーム"),
               "sex_education": re.compile("性教育|性の教育"),
               "assault_katakana": re.compile(r"(?<![ァ-ヺー])レイプ(?![ァ-ヺー])"),
               "download": re.compile("ダウンロード"), "unpunctuated_laugh": re.compile(r"[（(]笑[）)]$")}
# A marker occurrence is inspectable evidence for a follow-up, not a genre label.
FORM_PROBES.update({f"topic_cue/{name}": pattern for name, pattern in register_audit.TOPICS.items()})
FOCUS_TERMS = ("ムシャラフ", "野中広務", "山地災害", "河川情報", "警戒避難", "牛海綿状脳症", "交渉再開", "一九六一", "六倍")
FORM_PROBES.update({f"long_form/{word}": re.compile(re.escape(word)) for word in FOCUS_TERMS})
TRACKED_REFERENCE = ("pair/商品", "pair/紹介", "pair/記事", "pair/購入", "pair/客様", "pair/東京",
                     "pair/二十", "pair/日本", "pair/平成", "pair/整備", "katakana/サイト",
                     "katakana/サービス", "katakana/ブログ", "katakana/サイズ", "katakana/メートル")
SITE_LIMIT = 4
is_kanji = lru_cache(maxsize=16384)(fineweb_pilot.is_kanji)


def forms(text):
    last = ""
    for char in text:
        if is_kanji(char):
            yield "kanji/" + char
            if last:
                yield "pair/" + last + char
            last = char
        else:
            last = ""
    for word in kana_balance.katakana_runs(text):
        yield "katakana/" + word


def reference(path, minimum):
    if minimum < 1:
        raise ValueError("Reference support must be positive")
    docs, weighted = Counter(), Counter()
    documents = 0
    with zipfile.ZipFile(path) as archive, archive.open("core_SUW.txt") as core:
        rows = (line.rstrip("\r\n").split("\t") for line in io.TextIOWrapper(core, encoding="utf-8"))
        for (register, _), group in groupby(rows, key=lambda r:(r[0], r[1])):
            text = kanji_pair_pilot.reconstruct_sample(group)
            local = Counter(forms(text))
            docs.update(local.keys())
            weight = .5 if register in ("OW", "PN") else 1.
            weighted.update({k:count*weight for k,count in local.items()})
            documents += 1
    return {"sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "documents":documents,
            "minimum_sample_support":minimum,
            "frequent":{k:[n,weighted[k]] for k,n in sorted(docs.items()) if n>=minimum}}


def site_hash(url):
    try:
        host = urlsplit(url).hostname
    except ValueError:
        host = None
    if host:
        return hashlib.blake2b(register_audit.name_of_site(host).encode(), digest_size=12).hexdigest()
    return None


def merge_sites(sites, key, observed):
    if key in sites and sites[key] is None:
        return
    if observed is None:
        sites[key] = None
    else:
        site_set = sites.setdefault(key, set())
        site_set.update(observed)
        if len(site_set) >= SITE_LIMIT:
            sites[key] = None


def block_counts(directory, policy, shard, vocabulary, *, frame, coalesce=False):
    counts, support = Counter(), Counter()
    sites = {}
    n = ndocs = missing_hosts = 0
    with manifest.ShardManifest(directory, shard, policy, readonly=True) as stored:
        binding = stored.summary(frame=frame)
        from projected_parquet import ProjectedShardReader
        reader_context = ProjectedShardReader(shard) if coalesce else source.open_shard(shard, read_ahead=0)
        with reader_context as reader:
            for group, entries, _ in stored.blocks():
                if group != reader.groups[group.number]:
                    raise ValueError("Saved group boundaries differ from the source")
                if not entries:
                    continue
                wanted = {r:list(v) for r,v in groupby(entries, key=lambda e:e.row)}
                for row, record in reader.rows(group.number, columns=("text","url")):
                    items = wanted.pop(row, None)
                    if not items:
                        continue
                    domain = site_hash(record["url"])
                    ndocs += 1
                    missing_hosts += domain is None
                    local = Counter()
                    for e in items:
                        surface = e.recover(record["text"])
                        local.update(f for f in forms(surface) if f in vocabulary)
                        local.update("probe/" + name for name,pattern in FORM_PROBES.items() if pattern.search(surface))
                    n += len(items)
                    counts.update(local)
                    support.update(local.keys())
                    if domain:
                        for f in local:
                            merge_sites(sites, f, (domain,))
                if wanted:
                    raise ValueError("Source omitted a selected document")
    if n != binding["sentences"]:
        raise ValueError("Some selected spans did not participate in coverage")
    return {"shard":shard.number, "logical_sha256":binding["logical_sha256"],
            "documents":ndocs, "missing_host":missing_hosts, "sentences":n,
            "counts":counts, "support":support,
            "sites":{k:sorted(v) if v is not None else None for k,v in sites.items()}}


def read_checkpoint(path, plan, shard_digest):
    try:
        blob = json.loads(gzip.decompress(path.read_bytes()))
        st = blob["statistics"]
        if (blob["plan_sha256"] != plan or st["logical_sha256"] != shard_digest or
                hashlib.sha256(manifest.canonical(st)).hexdigest() != blob["statistics_sha256"]):
            raise ValueError("Coverage checkpoint does not match its source inventory")
        return st
    except (OSError, KeyError, json.JSONDecodeError) as exc:
        raise ValueError("Invalid coverage checkpoint") from exc


def assess(directory, table, workers, *, numbers=None, checkpoints=None, coalesce=False):
    if workers < 1:
        raise ValueError("Workers must be positive")
    state = manifest.candidate_status(directory)
    catalog = source.shards()
    shards = catalog if numbers is None else [catalog[n] for n in numbers]
    if numbers is None and state["complete_shards"] != len(shards):
        raise ValueError("Full-collection coverage requires complete decisions in every shard")
    policy = state["policy_sha256"]
    settings = json.loads((directory / "policy.json").read_bytes())
    vocabulary = table["frequent"].keys()
    cache = None
    if checkpoints is not None:
        import inspect
        import unicodedata
        rule = {"program":hashlib.sha256(Path(__file__).read_bytes()).hexdigest(), "policy":policy,
                "reference":hashlib.sha256(manifest.canonical(table)).hexdigest(), "unicode":unicodedata.unidata_version,
                "probes":{k:[rx.pattern,rx.flags] for k,rx in FORM_PROBES.items()},
                "upstream_functions":[inspect.getsource(f) for f in (register_audit.name_of_site,
                        kana_balance.katakana_runs, fineweb_pilot.is_kanji, kanji_pair_pilot.reconstruct_sample)],
                "katakana_ranges":[rx.pattern for rx in (kana_balance.CARRIERS,kana_balance.KATAKANA,kana_balance.KATAKANA_LETTER)]}
        plan = hashlib.sha256(manifest.canonical(rule)).hexdigest()
        cache = checkpoints / plan
        cache.mkdir(parents=True,exist_ok=True)
    def check(shard):
        frame = manifest.expected_frame(settings, shard)
        if cache is not None:
            path = cache / f"{shard.number:03d}.json.gz"
            if path.exists():
                with manifest.ShardManifest(directory,shard,policy,readonly=True) as part:
                    binding = part.summary(frame=frame)
                return read_checkpoint(path, plan, binding["logical_sha256"])
        result = block_counts(directory, policy, shard, vocabulary, frame=frame, coalesce=coalesce)
        if cache is not None:
            blob = {"plan_sha256":plan,"statistics":result,
                    "statistics_sha256":hashlib.sha256(manifest.canonical(result)).hexdigest()}
            manifest._publish(path, gzip.compress(manifest.canonical(blob),mtime=0))
        return result
    counts, support = Counter(), Counter()
    sites = {}
    documents = sentences = missing = 0
    binding = []
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for st in pool.map(check, shards):
            documents += st["documents"]
            sentences += st["sentences"]
            missing += st["missing_host"]
            binding.append(st["logical_sha256"])
            counts.update(st["counts"])
            support.update(st["support"])
            for key,observed in st["sites"].items():
                merge_sites(sites,key,observed)
    if numbers is None and sentences != state["sentences"]:
        raise ValueError("Reported coverage count differs from the selection")
    def summary(k):
        observed = sites.get(k,set())
        return {"occurrences":counts[k], "documents":support[k],
                "sites_capped_at_four":SITE_LIMIT if observed is None else len(observed)}
    by_type = defaultdict(Counter)
    gaps = {}
    for k, (doc_support, weighted) in table["frequent"].items():
        measured = summary(k)
        kind, form = k.split("/",1)
        by_type[kind]["reference_forms"] += 1
        level = measured["sites_capped_at_four"]
        by_type[kind]["sites_" + str(level)] += 1
        if level < SITE_LIMIT:
            gaps[k] = {"reference_documents":doc_support,
                       "weighted_reference_occurrences":weighted, **measured}
    profiles = {}
    tracked = {}
    for kind in by_type:
        expected = {k:stat[1] for k,stat in table["frequent"].items() if k.startswith(kind + "/")}
        ref_total, web_total = sum(expected.values()), sum(counts[k] for k in expected)
        if not ref_total or not web_total:
            continue
        for k in TRACKED_REFERENCE:
            if k in expected:
                tracked[k] = {**summary(k), "reference_documents":table["frequent"][k][0],
                              "weighted_core_per_10000":round(10000*expected[k]/ref_total,2),
                              "selection_per_10000":round(10000*counts[k]/web_total,2)}
        contrasts = []
        for k, ref_count in expected.items():
            if table["frequent"][k][0] < 10 or support[k] < 10:
                continue
            ref_rate, web_rate = 10000 * ref_count/ref_total, 10000 * counts[k]/web_total
            contrasts.append((web_rate-ref_rate, k.split("/",1)[1], round(ref_rate,2), round(web_rate,2)))
        contrasts.sort()
        profiles[kind] = {"denominator":"occurrences of this class included in the reference vocabulary",
                          "weighted_core_occurrences":ref_total, "selection_occurrences":web_total,
                          "columns":["form","weighted_core_per_10000","selection_per_10000"],
                          "higher_in_core":[item[1:] for item in contrasts[:12] if item[0]<0],
                          "higher_in_selection":[item[1:] for item in reversed(contrasts[-12:]) if item[0]>0]}
    return {"source":source.REVISION, "policy":policy, "shards":len(shards),
            "scope":"complete_selection" if numbers is None else "specified_shards",
            "shard_numbers":[s.number for s in shards],
            "ordered_logical_hashes_sha256":hashlib.sha256(manifest.canonical(binding)).hexdigest(),
            "tracked_reference_forms":tracked, "sentences_replayed":sentences, "contributing_documents":documents, "documents_without_hostname":missing,
            "reference":{k:v for k,v in table.items() if k!="frequent"}, "support_by_type":by_type,
            "reference_forms_in_fewer_than_four_sites":gaps, "frequency_contrasts":profiles,
            "reading_and_genre_probes":{k:summary("probe/"+k) for k in sorted(FORM_PROBES)}}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("directory", type=Path)
    p.add_argument("--bccwj-core", type=Path, required=True)
    p.add_argument("--minimum-reference-documents", type=int, default=5)
    p.add_argument("--workers", type=int, default=3)
    p.add_argument("--coalesce", action="store_true", help="Read adjacent source columns in one bounded request")
    p.add_argument("--shards", help="Only measure this half-open range of completed shards, e.g. 0:2")
    p.add_argument("--checkpoints", type=Path, help="Private directory for verified, resumable per-shard aggregates")
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()
    from collect_selection import _shard_range
    numbers = _shard_range(a.shards, len(source.shards())) if a.shards is not None else None
    result = assess(a.directory, reference(a.bccwj_core, a.minimum_reference_documents), a.workers,
                    numbers=numbers, checkpoints=a.checkpoints, coalesce=a.coalesce)
    a.output.parent.mkdir(parents=True, exist_ok=True)
    manifest._publish(a.output, manifest.canonical(result) + b"\n")
    print(json.dumps({k:result[k] for k in ("sentences_replayed","contributing_documents","support_by_type")}))
