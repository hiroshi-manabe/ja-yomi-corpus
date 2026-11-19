"""Find BCCWJ content lemmas missing from a fixed numbered 100,000-sentence file.

The main definition of 'reasonably common' is >=20 distinct BCCWJ source excerpts.
The complete zero set for >=10 also allows a sensitivity check. Original and NFKC
substring evidence is counted in separate passes over the local sentence centers.
"""

import argparse
import json
import re
import shutil
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path

import compare_core_vocabulary as vocab

THRESHOLDS = (10, 20, 30, 50, 100)
TRACKED = ("文学", "入院", "逮捕", "容疑", "合意", "判決", "整備", "障害")
EARLIER = Path(__file__).resolve().parents[1] / "docs/bccwj-word-coverage.json"
EARLIER_SHA = "a16af82a2a5ec0f4cbdefbd1b56d2a4c0b7584a718ee87d39513bc0f468f7098"
URL_COMPONENTS = {"http", "https", "www", "co", "jp", "com", "html", "htm", "net", "org"}
SAMPLE_SIZE = 100_000


def nfkc(text):
    return unicodedata.normalize("NFKC", text)


def form_flags(lemma):
    normalized = nfkc(lemma)
    flags = []
    if normalized != lemma:
        flags.append("nfkc_changes_spelling")
    if any(c.isdecimal() for c in normalized):
        flags.append("includes_decimal_digit")
    if normalized.lower() in URL_COMPONENTS:
        flags.append("resembles_url_component")
    if re.fullmatch("[a-zA-Z]", normalized):
        flags.append("single_latin_letter")
    return flags


def category(key):
    if key[1]:
        return "proper_name"
    if form_flags(key[2]):
        return "format_sensitive"
    return "ordinary"


@dataclass
class Reference:
    raw: Counter
    weighted_twice: Counter
    support: Counter
    reg_hits: dict
    reg_docs: dict
    max_excerpt_twice: Counter
    summary: dict
    ranks: dict
    order: list


def reference(core, tokenizer, dictionary):
    if vocab.file_sha(core) != vocab.CORE_SHA or vocab.file_sha(EARLIER) != EARLIER_SHA:
        raise ValueError("The licensed core or prior registered reference differs")
    prior = json.loads(EARLIER.read_bytes())
    if dictionary != prior["mecab"]:
        raise ValueError("MeCab or IPADIC differs from the earlier comparison")
    records = defaultdict(Counter)
    sentences = fallback = 0
    for doc, tokens, unknown in vocab.tokenize_corpus(vocab.core_sentences(core), tokenizer):
        records[doc].update(tokens)
        sentences += 1
        fallback += unknown
    raw, weighted, support, max_excerpt = Counter(), Counter(), Counter(), Counter()
    reg_hits, reg_docs = defaultdict(Counter), defaultdict(Counter)
    for (register, _), counts in records.items():
        raw.update(counts)
        support.update(counts.keys())
        reg_hits[register].update(counts)
        reg_docs[register].update(counts.keys())
        weight = 1 if register in {"OW", "PN"} else 2
        for token, count in counts.items():
            weighted[token] += weight * count
            max_excerpt[token] = max(max_excerpt[token], weight * count)
    summary = {
        "documents": len(records),
        "sentences": sentences,
        "content_tokens": raw.total(),
        "weighted_content_tokens": weighted.total() / 2,
        "surface_fallback_tokens": fallback,
        "content_types": len(raw),
    }
    if any(prior["core"].get(k) != v for k, v in summary.items()):
        raise ValueError("Retokenization failed parity with the full BCCWJ reference")
    order = vocab.ranked(weighted, tokenizer)
    ranks = {t: i for i, t in enumerate(order, 1)}
    summary["by_register"] = {
        r: {
            "excerpts": sum(reg == r for reg, _ in records),
            "content_tokens": counts.total(),
            "weighted": 0.5 if r in {"OW", "PN"} else 1,
        }
        for r, counts in sorted(reg_hits.items())
    }
    summary["distinct_types_by_minimum_excerpt_support"] = {
        str(k): sum(n >= k for n in support.values()) for k in THRESHOLDS
    }
    summary["distinct_types_with_50_weighted_tokens"] = sum(n >= 100 for n in weighted.values())
    return Reference(raw, weighted, support, reg_hits, reg_docs, max_excerpt, summary, ranks, order)


def compile_literals(terms):
    index = defaultdict(list)
    for term in sorted(set(terms)):
        if not term:
            raise ValueError("Empty literal vocabulary key")
        index[term[0]].append(term)
    return index


def matched_literals(sentence, index):
    hits = set()
    for position, first in enumerate(sentence):
        for term in index.get(first, ()):
            if sentence.startswith(term, position):
                hits.add(term)
    return hits


def substrings(path, queries):
    literal_index = compile_literals(queries)
    normalized_index = compile_literals(nfkc(word) for word in queries)
    raw, normalized = Counter(), Counter()
    for _, sentence in vocab.read_numbered(path):
        raw.update(matched_literals(sentence, literal_index))
        normalized.update(matched_literals(nfkc(sentence), normalized_index))
    return raw, normalized


def comparison_inputs(earlier_path, frame_path):
    """Use only the published earlier aggregate and the two public frame receipts."""
    old_frame_path = EARLIER.parent / "retained-100000-frame.json"
    old_sha = vocab.file_sha(earlier_path)
    old_frame_sha = vocab.file_sha(old_frame_path)
    if (
        old_sha != "8e517009785ca874179db18da9e0e7745a0094e5d90cf7f437215d950e136a13"
        or old_frame_sha != "20a61078aafd5e77e1c76bfe0fcb28153b84d446ddd8ec211187ef0e8ed2c0df"
    ):
        raise ValueError("Expected the published earlier 100,000-sentence aggregate and frame")
    old = json.loads(earlier_path.read_bytes())
    base_frame = json.loads(old_frame_path.read_bytes())
    current = json.loads(frame_path.read_bytes())
    for key in (
        "fineweb_revision",
        "frame_seed",
        "draw_seed",
        "groups",
        "shards",
        "shard_groups",
        "written_sentences",
    ):
        if base_frame[key] != current[key]:
            raise ValueError("The compared release samples do not share the declared sampling design")
    if (
        base_frame["text_file_sha256"] != old["web"]["numbered_file_sha256"]
        or current["historical_frame_sha256"] != old_frame_sha
        or current["text_file_sha256"] == base_frame["text_file_sha256"]
    ):
        raise ValueError("Sample receipts or old lexical measurements differ")
    return old, {
        "old_aggregate_sha256": old_sha,
        "old_frame_sha256": old_frame_sha,
        "current_frame_sha256": vocab.file_sha(frame_path),
        "current_numbered_text_sha256": current["text_file_sha256"],
    }


def old_measurements(earlier):
    terms = {}
    groups = [
        earlier["web"]["predeclared_followup_terms"],
        earlier["web"]["unobserved_keys_with_at_least_10_core_excerpts"],
        earlier["web"]["weighted_frequency_50_regardless_of_excerpt_support"]["unobserved_keys"],
    ]
    for rows in groups:
        for entry in rows:
            key = entry["pos"], entry["proper_noun"], entry["lemma"]
            if key in terms and terms[key] != entry:
                raise ValueError("Earlier measurements disagree for one lexical key")
            terms[key] = entry
    return terms


def evaluate(reference, tokenizer, path, expected_size, *, previous=None):
    counts = Counter()
    sentence_count = fallback = 0
    for _, tokens, unknown in vocab.tokenize_corpus(vocab.read_numbered(path), tokenizer):
        counts.update(tokens)
        sentence_count += 1
        fallback += unknown
    if sentence_count != expected_size or not counts:
        raise ValueError("Wrong web sentence count or empty token sample")
    web_normal_forms = defaultdict(list)
    for token in counts:
        web_normal_forms[nfkc(tokenizer.keys[token][2])].append(token)
    zeros = [t for t in reference.order if reference.support[t] >= THRESHOLDS[0] and t not in counts]
    watched = [tokenizer.ids[("名詞", False, lemma)] for lemma in TRACKED]
    frequent = [t for t in reference.order if reference.weighted_twice[t] >= 100]
    frequent_zeros = [t for t in frequent if t not in counts]
    earlier_keys = old_measurements(previous) if previous is not None else {}
    queries = {tokenizer.keys[t][2] for t in (*zeros, *frequent_zeros, *watched)} | {
        key[2] for key in earlier_keys
    }
    raw_literals, normalized_literals = substrings(path, queries)
    expected_scale = counts.total() / reference.weighted_twice.total()

    def describe(t):
        pos, proper, lemma = tokenizer.keys[t]
        postings = web_normal_forms.get(nfkc(lemma), ())
        comparable = [i for i in postings if tokenizer.keys[i][:2] == (pos, proper)]
        by_register_weighted = {
            r: hits[t] * (0.5 if r in {"OW", "PN"} else 1)
            for r, hits in reference.reg_hits.items()
            if hits[t]
        }
        highest_register = max(by_register_weighted.values())
        return {
            "lemma": lemma,
            "pos": pos,
            "proper_noun": proper,
            "category": category(tokenizer.keys[t]),
            "format_flags": form_flags(lemma),
            "weighted_core_frequency_rank": reference.ranks[t],
            "core_content_tokens": reference.raw[t],
            "core_weighted_tokens": reference.weighted_twice[t] / 2,
            "core_excerpts": reference.support[t],
            "largest_single_excerpt_weighted_tokens": reference.max_excerpt_twice[t] / 2,
            "largest_single_excerpt_share": round(
                reference.max_excerpt_twice[t] / reference.weighted_twice[t], 6
            ),
            "largest_registers": sorted(r for r, n in by_register_weighted.items() if n == highest_register),
            "largest_register_share": round(2 * highest_register / reference.weighted_twice[t], 6),
            "core_by_register": {
                r: {"tokens": reference.reg_hits[r][t], "excerpts": reference.reg_docs[r][t]}
                for r in sorted(reference.reg_hits)
                if reference.reg_hits[r][t]
            },
            "expected_web_tokens_at_weighted_core_rate": round(
                expected_scale * reference.weighted_twice[t], 2
            ),
            "web_exact_key_tokens": counts[t],
            "web_nfkc_same_pos_and_proper_tokens": sum(counts[i] for i in comparable),
            "web_nfkc_same_pos_tokens": sum(counts[i] for i in postings if tokenizer.keys[i][0] == pos),
            "web_nfkc_any_pos_tokens": sum(counts[i] for i in postings),
            "web_nfkc_same_key_forms": [
                {"lemma": tokenizer.keys[i][2], "tokens": counts[i]}
                for i in sorted(comparable, key=lambda i: (-counts[i], tokenizer.keys[i]))
            ],
            "web_literal_exact_sentences": raw_literals[lemma],
            "web_literal_nfkc_sentences": normalized_literals[nfkc(lemma)],
        }

    details = [describe(t) for t in zeros]
    thresholds = {}
    for n in THRESHOLDS:
        population = [t for t in reference.order if reference.support[t] >= n]
        table = [r for r in details if r["core_excerpts"] >= n]
        if len(table) != sum(t not in counts for t in population):
            raise ValueError("Incomplete zero-case table")
        category_counts = {}
        for cat in ("ordinary", "proper_name", "format_sensitive"):
            members = [t for t in population if category(tokenizer.keys[t]) == cat]
            category_counts[cat] = {
                "types": len(members),
                "unobserved": sum(t not in counts for t in members),
            }
        thresholds[str(n)] = {
            "reference_types": len(population),
            "observed": len(population) - len(table),
            "unobserved": len(table),
            "by_category": category_counts,
            "zero_keys_with_nfkc_standalone_witness": sum(
                bool(r["web_nfkc_same_pos_and_proper_tokens"]) for r in table
            ),
            "zero_keys_with_exact_literal_witness": sum(
                bool(r["web_literal_exact_sentences"]) for r in table
            ),
            "zero_keys_with_nfkc_literal_witness": sum(bool(r["web_literal_nfkc_sentences"]) for r in table),
        }
    outcome = {
        "numbered_file_sha256": vocab.file_sha(path),
        "sentences": sentence_count,
        "surface_fallback_tokens": fallback,
        "vs_full_core": vocab.coverage(counts, reference.weighted_twice, reference.order),
        "by_reference_excerpt_support": thresholds,
        "weighted_frequency_50_regardless_of_excerpt_support": {
            "reference_types": len(frequent),
            "observed": len(frequent) - len(frequent_zeros),
            "unobserved": len(frequent_zeros),
            "unobserved_below_primary_excerpt_threshold": sum(
                reference.support[t] < 20 for t in frequent_zeros
            ),
            "unobserved_below_sensitivity_excerpt_threshold": sum(
                reference.support[t] < 10 for t in frequent_zeros
            ),
            "unobserved_keys": [describe(t) for t in frequent_zeros],
        },
        "unobserved_keys_with_at_least_10_core_excerpts": details,
        "predeclared_followup_terms": [describe(t) for t in watched],
    }
    if earlier_keys:
        rows = []
        for key, old in earlier_keys.items():
            now = describe(tokenizer.ids[key])
            item = {
                "pos": key[0],
                "proper_noun": key[1],
                "lemma": key[2],
                "core_excerpts": old["core_excerpts"],
            }
            for field in (
                "web_exact_key_tokens",
                "web_nfkc_same_pos_and_proper_tokens",
                "web_literal_exact_sentences",
                "web_literal_nfkc_sentences",
            ):
                item[field] = {"earlier": old[field], "current": now[field]}
            rows.append(item)
        outcome["comparison_to_earlier"] = {
            "old_content_tokens": previous["web"]["vs_full_core"]["sample_tokens"],
            "current_content_tokens": counts.total(),
            "scope": "Eight predeclared common nouns and every earlier measured key absent at >=10 excerpts or >=50 weighted occurrences; both samples contain 100,000 selected sentences from the same 240 source groups.",
            "word_counts": rows,
        }
    return outcome


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--core", type=Path, required=True)
    cli.add_argument("--mecab", default=shutil.which("mecab") or "mecab")
    inputs = cli.add_mutually_exclusive_group(required=True)
    inputs.add_argument("--sample", type=Path)
    inputs.add_argument("--reference-only", action="store_true")
    cli.add_argument(
        "--known-words",
        type=Path,
        help="Optionally save non-name dictionary base counts in an owner-only directory",
    )
    cli.add_argument("--compare-earlier", type=Path, help="Compare against the public earlier 100k aggregate")
    cli.add_argument("--frame", type=Path, help="Public corrected collection receipt for the comparison")
    args = cli.parse_args()
    if bool(args.compare_earlier) != bool(args.frame) or (args.compare_earlier and not args.sample):
        cli.error("--compare-earlier and --frame must be provided together with --sample")
    previous, binding = (
        comparison_inputs(args.compare_earlier, args.frame) if args.compare_earlier else (None, None)
    )
    if binding and vocab.file_sha(args.sample) != binding["current_numbered_text_sha256"]:
        cli.error("The provided sample does not match its public frame receipt")

    if args.known_words and not args.sample:
        cli.error("--known-words requires --sample")
    dic, identity = vocab.dictionary(args.mecab)
    tokenizer = vocab.Tokenizer(args.mecab, dic)
    core = reference(args.core, tokenizer, identity)
    report = {
        "format": "bccwj-content-vocabulary-gaps-v1",
        "reference_sha256": vocab.CORE_SHA,
        "prior_comparison_sha256": EARLIER_SHA,
        "mecab": identity,
        "unicode": unicodedata.unidata_version,
        "main_minimum_excerpt_support": 20,
        "sensitivity_minimum_excerpt_support": list(THRESHOLDS),
        "rank_definition": "Descending half-weight OW/PN core token frequency; ties by (POS, proper flag, exact lemma).",
        "category_definition": "Proper-noun tags first. Among other keys, NFKC-changing spellings, decimals, URL-like tokens and single Latin letters are tagged format_sensitive. These flags do not establish that a token is spurious.",
        "witness_definition": "Exact-key zeros keep their POS and proper flag. NFKC token comparisons merge exact Unicode NFKC spellings without case folding. Literal counts are distinct numbered sentences containing that substring, including embedded matches.",
        "core": core.summary,
    }
    if args.sample:
        if args.known_words:
            tokenizer.known_base_counts = Counter()
        report["web"] = evaluate(core, tokenizer, args.sample, SAMPLE_SIZE, previous=previous)
        if binding:
            report["web"]["comparison_to_earlier"]["binding"] = binding
    if args.known_words:
        from selection_manifest import _publish, canonical

        directory = args.known_words.parent
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        if directory.is_symlink() or directory.stat().st_mode & 0o077:
            raise ValueError("The count file must be in an owner-only directory")
        entries = sorted(
            (tokenizer.keys[i][0], tokenizer.keys[i][2], n)
            for i, n in tokenizer.known_base_counts.items()
            if not tokenizer.keys[i][1]
        )
        private = {
            "definition": "Web occurrences with an assigned IPADIC base form, excluding proper-noun tags",
            "numbered_file_sha256": report["web"]["numbered_file_sha256"],
            "dictionary_sys_sha256": identity["files_sha256"]["sys.dic"],
            "entries": entries,
        }
        _publish(args.known_words, canonical(private) + b"\n")
    print(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
