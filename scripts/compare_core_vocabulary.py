"""Measure written content-word coverage of numbered Web sentences against the 2011 BCCWJ core.

Both sides use one UTF-8 MeCab/IPADIC dictionary. A type consists of coarse POS, proper-name
flag and dictionary base form (exact surface fallback). Half-weight newspaper and white-paper
tokens in the reference. Twelve same-size BCCWJ controls draw sentences from source samples
disjoint from the evaluation half, with half sampling weight in those two registers.
"""

import argparse
import hashlib
import io
import json
import random
import re
import shutil
import statistics
import subprocess
from collections import Counter, defaultdict
from itertools import groupby
from pathlib import Path
from zipfile import ZipFile

from kanji_pair_pilot import reconstruct_sample

CORE_SHA = "3e36a37557d62b5ff1d8d2b5a68dfc6da0b805139f0be6591d1153b38b2aca51"
SEED = 2026112101
DRAWS = 12
TOPS = (100, 500, 1000, 5000)
KANA_MARKS = frozenset("ーｰ々〻ゝゞヽヾ〱〲〳〴〵")
NUMBER = re.compile(r"^([0-9]+)(?:\u3000|\t| +)(.+)$")


def file_sha(path):
    with open(path, "rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def dictionary(binary):
    # MeCab 0.996 exits 1 after printing a successful -D report.
    info = subprocess.run([binary, "-D"], text=True, capture_output=True, check=False)
    if info.returncode not in (0, 1) or info.stderr:
        raise ValueError("Cannot inspect the local MeCab dictionary")
    result = info.stdout
    if result.count("filename:") != 1:
        raise ValueError("Use a single system dictionary without a user dictionary")
    fields = dict(re.findall(r"^(\w+(?: \w+)?):\s*([^\n]+)", result, re.MULTILINE))
    directory = Path(fields["filename"]).parent
    if directory.name != "ipadic" or fields["charset"].lower().replace("-", "") != "utf8":
        raise ValueError("This comparison expects UTF-8 IPADIC")
    files = {
        name: file_sha(directory / name) for name in ("sys.dic", "unk.dic", "matrix.bin", "char.bin", "dicrc")
    }
    return directory, {
        "executable_version": subprocess.check_output([binary, "-v"], text=True).strip(),
        "name": "IPADIC",
        "charset": fields["charset"],
        "dictionary_words": int(fields["size"]),
        "files_sha256": files,
    }


def content(pos, subtype):
    if pos == "名詞":
        return subtype not in {"数", "代名詞", "接尾", "非自立", "接続詞的", "特殊"}
    if pos in {"動詞", "形容詞"}:
        return subtype == "自立"
    return pos == "副詞"


class Tokenizer:
    def __init__(self, binary, directory):
        self.binary = binary
        self.directory = directory
        self.ids = {}
        self.keys = []
        self.known_base_counts = None  # Optional per-occurrence counts for dictionary base forms.

    def tokenize(self, lines):
        if any(any(c in text for c in "\r\n\0") for text in lines):
            raise ValueError("Unexpected line break in a source sentence")
        size = max(len(t.encode("utf-8")) for t in lines) + 1024
        proc = subprocess.run(
            [self.binary, "-d", str(self.directory), "-b", str(max(8192, size))],
            input=("\n".join(lines) + "\n").encode("utf-8"),
            capture_output=True,
            check=True,
        )
        sentences, current = [], []
        unknown = 0
        for line in proc.stdout.decode("utf-8").split("\n"):
            if not line:
                continue
            if line == "EOS":
                sentences.append((tuple(current), unknown))
                current, unknown = [], 0
                continue
            surface, categories = line.split("\t", 1)
            tags = categories.split(",")
            if not content(tags[0], tags[1]) or not any(c.isalpha() and c not in KANA_MARKS for c in surface):
                continue
            fallback = len(tags) < 7 or tags[6] == "*"
            unknown += fallback
            key = (tags[0], tags[0] == "名詞" and tags[1] == "固有名詞", surface if fallback else tags[6])
            token = self.ids.get(key)
            if token is None:
                token = len(self.keys)
                self.ids[key] = token
                self.keys.append(key)
            if self.known_base_counts is not None and not fallback:
                self.known_base_counts[token] += 1
            current.append(token)
        if len(sentences) != len(lines) or current or proc.stderr:
            raise ValueError("MeCab did not process one complete output per source sentence")
        return sentences


def core_sentences(path):
    with ZipFile(path) as archive, archive.open("core_SUW.txt") as member:
        table = (line.rstrip("\r\n").split("\t") for line in io.TextIOWrapper(member, encoding="utf8"))
        for identity, rows in groupby(table, key=lambda row: (row[0], row[1])):
            current = []
            for row in rows:
                if row[9] == "B" and current:
                    yield identity, reconstruct_sample(current)
                    current = []
                current.append(row)
            if current:
                yield identity, reconstruct_sample(current)


def tokenize_corpus(records, tokenizer):
    batch = []
    for record in records:
        batch.append(record)
        if len(batch) >= 512:
            yield from _process(batch, tokenizer)
            batch.clear()
    if batch:
        yield from _process(batch, tokenizer)


def _process(batch, tokenizer):
    tokenized = tokenizer.tokenize([text for _, text in batch])
    for (key, _), (tokens, unknown) in zip(batch, tokenized, strict=True):
        yield key, tokens, unknown


def read_numbered(path):
    for index, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        match = NUMBER.fullmatch(line)
        if match is None or int(match.group(1)) != index:
            raise ValueError(f"Expected a numbered sentence at input line {index}")
        yield index, match.group(2)


def heldout_docs(identities):
    regs = defaultdict(list)
    for key in identities:
        regs[key[0]].append(key)
    selected = set()
    for values in regs.values():
        ordered = sorted(values, key=lambda k: hashlib.sha256(f"{SEED}:{k[0]}:{k[1]}".encode()).digest())
        selected.update(ordered[::2])
    return selected


def ranked(reference, tokenizer):
    return sorted(reference, key=lambda t: (-reference[t], tokenizer.keys[t]))


def div(a, b):
    return round(a / b, 6) if b else None


def coverage(sample, reference, top):
    matched = reference.keys() & sample.keys()
    return {
        "reference_types": len(reference),
        "sample_types": len(sample),
        "matched_types": len(matched),
        "sample_tokens": sum(sample.values()),
        "reference_type_coverage": div(len(matched), len(reference)),
        "reference_token_coverage": div(sum(reference[t] for t in matched), sum(reference.values())),
        "sample_tokens_seen_in_reference": div(sum(sample[t] for t in matched), sum(sample.values())),
        "top_types_hit": {str(n): sum(t in sample for t in top[:n]) for n in TOPS},
    }


def baseline(reference, top, source, sentence_count, token_count):
    observations = defaultdict(list)
    for iteration in range(DRAWS):
        rng = random.Random(SEED + iteration)
        # An exponential-race permutation gives a weighted draw without replacement.
        # The white-paper and newspaper sentences enter with half the ordinary weight.
        order = sorted(range(len(source)), key=lambda i: rng.expovariate(source[i][0]))
        by_sentence, by_token = Counter(), Counter()
        sentence_docs, token_docs = set(), set()
        need = token_count
        for n, i in enumerate(order, 1):
            _, tokens, doc = source[i]
            if n <= sentence_count:
                by_sentence.update(tokens)
                sentence_docs.add(doc)
            if need:
                part = tokens[:need]
                by_token.update(part)
                if part:
                    token_docs.add(doc)
                need -= len(part)
            if need == 0 and n >= sentence_count:
                break
        if need or sentence_count > len(source):
            raise ValueError("The held-out comparison pool is too small for the requested sample")
        for name, counts, docs in [
            ("equal_sentences", by_sentence, sentence_docs),
            ("equal_tokens", by_token, token_docs),
        ]:
            summary = coverage(counts, reference, top)
            observations[name].append(
                {
                    k: v
                    for k, v in summary.items()
                    if k
                    in {
                        "sample_tokens",
                        "sample_types",
                        "matched_types",
                        "reference_type_coverage",
                        "reference_token_coverage",
                        "sample_tokens_seen_in_reference",
                    }
                }
                | {"top1000_hit": summary["top_types_hit"]["1000"], "contributing_source_samples": len(docs)}
            )
    return {
        name: {
            k: {"min": min(vals), "median": statistics.median(vals), "max": max(vals)}
            for k in rows[0]
            for vals in [[r[k] for r in rows]]
        }
        for name, rows in observations.items()
    }


def study(core, paths, binary):
    if file_sha(core) != CORE_SHA:
        raise ValueError("Expected the licensed 2011 BCCWJ core")
    dic, identity = dictionary(binary)
    tokenizer = Tokenizer(binary, dic)
    doc_tokens = defaultdict(Counter)
    sentences = []
    unknown = 0
    for doc, tokens, n in tokenize_corpus(core_sentences(core), tokenizer):
        doc_tokens[doc].update(tokens)
        sentences.append((doc, tokens))
        unknown += n
    heldout = heldout_docs(doc_tokens)
    full, target, support = Counter(), Counter(), Counter()
    for doc, counts in doc_tokens.items():
        weight = 1 if doc[0] in {"OW", "PN"} else 2
        support.update(counts.keys())
        for word, count in counts.items():
            full[word] += count * weight
            if doc in heldout:
                target[word] += count * weight
    reference_order = ranked(full, tokenizer)
    heldout_order = ranked(target, tokenizer)
    pool = [
        (0.5 if doc[0] in {"OW", "PN"} else 1, tokens, doc) for doc, tokens in sentences if doc not in heldout
    ]
    output = {
        "core_sha256": CORE_SHA,
        "mecab": identity,
        "core": {
            "documents": len(doc_tokens),
            "sentences": len(sentences),
            "content_tokens": sum(c.total() for c in doc_tokens.values()),
            "weighted_content_tokens": sum(full.values()) / 2,
            "surface_fallback_tokens": unknown,
            "content_types": len(full),
            "common_reference_docs": len(heldout),
            "baseline_pool_docs": len(doc_tokens) - len(heldout),
            "baseline_pool_sentences": len(pool),
        },
        "seed": SEED,
        "control_draws": DRAWS,
        "samples": {},
    }
    for name, path in paths:
        counts = Counter()
        sent = unknown = 0
        for _, tokens, n in tokenize_corpus(read_numbered(path), tokenizer):
            counts.update(tokens)
            sent += 1
            unknown += n

        def no_proper(seq):
            return Counter({k: v for k, v in seq.items() if not tokenizer.keys[k][1]})

        reference_common, sample_common = no_proper(full), no_proper(counts)
        top_typical = [t for t in reference_order if not tokenizer.keys[t][1] and support[t] >= 15]
        typical_absent = [t for t in top_typical if t not in counts][:15]
        expected_scale = counts.total() / full.total()
        typical_low = [
            t
            for t in top_typical
            if full[t] * expected_scale >= 10 and 0 < counts[t] < 0.5 * full[t] * expected_scale
        ][:15]

        def details(t, counts=counts, expected_scale=expected_scale):
            return {
                "lemma": tokenizer.keys[t][2],
                "pos": tokenizer.keys[t][0],
                "core_weighted_tokens": full[t] / 2,
                "core_documents": support[t],
                "web_tokens": counts[t],
                "web_expected_at_core_rate": round(full[t] * expected_scale, 1),
            }

        bands = {}
        for lo, hi in ((1, 1), (2, 4), (5, 19), (20, 99), (100, max(support.values()))):
            members = {t for t in full if lo <= support[t] <= hi}
            bands[f"{lo}-{hi}"] = {"types": len(members), "hit": len(members & counts.keys())}
        output["samples"][name] = {
            "sha256": file_sha(path),
            "sentences": sent,
            "surface_fallback_tokens": unknown,
            "vs_full_core": coverage(counts, full, reference_order),
            "vs_full_core_excluding_proper_nouns": coverage(
                sample_common, reference_common, ranked(reference_common, tokenizer)
            ),
            "by_core_document_support": bands,
            "frequent_unattested": list(map(details, typical_absent)),
            "frequent_less_than_half_expected": list(map(details, typical_low)),
            "vs_heldout_core": coverage(counts, target, heldout_order),
            "bccwj_control_vs_same_heldout_core": baseline(target, heldout_order, pool, sent, counts.total()),
        }
    return output


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--core", type=Path, required=True)
    ap.add_argument("--sample", action="append", nargs=2, metavar=("NAME", "NUMBERED_FILE"), required=True)
    ap.add_argument("--mecab", default=shutil.which("mecab") or "mecab")
    args = ap.parse_args()
    if len({k for k, _ in args.sample}) != len(args.sample):
        ap.error("Each input name must be distinct")
    print(
        json.dumps(
            study(args.core, [(k, Path(p)) for k, p in args.sample], args.mecab), ensure_ascii=False, indent=2
        )
    )
