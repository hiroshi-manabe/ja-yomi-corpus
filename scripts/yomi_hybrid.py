"""Prefer the 6-gram segmentation where its boundaries have corpus support."""

import argparse
from collections import defaultdict
from dataclasses import dataclass
import gzip
from itertools import pairwise
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from bccwj_full_b import NUMBER_LIST_OR_RANGE
from yomi_ngram import decode, digest, input_texts, load_model, snapshot_units, unit_tokens
from yomi_segmentation import MERGE_RULE_VERSION, numeric_postprocess, prepare_units, sudachi_b, sudachi_b_lexicon, sudachi_versions

PROPOSAL_CACHE_VERSION = 1
MIN_EXCERPTS = 2
NOMINAL_MERGE_EXCERPTS = 10
PROTECTED_POS = {"動詞", "形容詞", "助動詞"}
NOMINAL_POS = {"名詞", "接頭辞", "接尾辞"}


def signature(metadata):
    return {key: metadata[key] for key in ("merge_rule_version", "sudachi", "snapshots")}


@dataclass
class Support:
    units: dict
    pairs: dict
    dictionary_b_units: frozenset[str] | None = None

    @classmethod
    def load(cls, directory):
        metadata = json.loads((directory / "metadata.json").read_text(encoding="utf-8"))
        with gzip.open(directory / "support.json.gz", "rt", encoding="utf-8") as stream:
            data = json.load(stream)
        if data["training"] != signature(metadata):
            raise ValueError("The support index belongs to a different training snapshot")
        b_units = data.get("dictionary_b_units")
        return cls(data["units"], {(a, b): count for a, b, count in data["pairs"]},
                   frozenset(b_units) if b_units is not None else None)


def index_support(directory, paths):
    metadata = json.loads((directory / "metadata.json").read_text(encoding="utf-8"))
    if ([digest(path) for path in paths] != [s["sha256"] for s in metadata["snapshots"]]
            or metadata["sudachi"] != sudachi_versions()
            or metadata["merge_rule_version"] != MERGE_RULE_VERSION):
        raise ValueError("Use the model's training snapshots and Sudachi versions")
    tokenize = sudachi_b()
    unit_sources, pair_sources = defaultdict(set), defaultdict(set)
    for snapshot, path in enumerate(paths):
        for number, record, units in snapshot_units(path, tokenize):
            source = (snapshot, record.get("register"), record.get("sample", record.get("id", number)))
            surfaces = [surface for _, _, surface in units]
            for surface in set(surfaces):
                unit_sources[surface].add(source)
            for pair in set(pairwise([None, *surfaces, None])):
                pair_sources[pair].add(source)
    is_b_unit = sudachi_b_lexicon()
    data = dict(training=signature(metadata),
                dictionary_b_units=sorted(surface for surface in unit_sources if is_b_unit(surface)),
                units={surface: len(unit_sources[surface]) for surface in sorted(unit_sources)},
                pairs=[(*pair, len(pair_sources[pair]))
                       for pair in sorted(pair_sources, key=lambda p: (p[0] or "", p[1] or ""))])
    with TemporaryDirectory(dir=directory) as scratch:
        path = Path(scratch) / "support.json.gz"
        with gzip.open(path, "wt", encoding="utf-8") as stream:
            json.dump(data, stream, ensure_ascii=False, separators=(",", ":"))
        path.replace(directory / path.name)
    return len(unit_sources), len(pair_sources)


def blocks(text, baseline, preferred):
    """Yield regions whose outer boundaries are present in both hypotheses."""
    left = {start: i for i, (start, _, _) in enumerate(baseline)}
    right = {start: i for i, (start, _, _) in enumerate(preferred)}
    left[len(text)], right[len(text)] = len(baseline), len(preferred)
    for start, end in pairwise(sorted(left.keys() & right.keys())):
        yield baseline[left[start]:left[end]], preferred[right[start]:right[end]]


def require_either_context(regions, decisions, character_orders, support):
    """Remove choices whose supported neighbor would be absent in the output."""
    changed = {r["start"]: r for r in decisions}
    selected = {}
    for i, (baseline, candidate) in enumerate(regions):
        if baseline == candidate:
            continue
        begin, end = baseline[0][0], baseline[-1][1]
        decision = changed[begin]
        decision["left_context_order"] = character_orders[begin]
        # The cache omits EOS. An observed unit-to-EOS pair attests the bigram.
        decision["right_context_order"] = (character_orders[end] if end < len(character_orders)
                                           else 2 if support.pairs.get((candidate[-1][2], None)) else 1)
        if decision["reason"] == "character_bigram":
            selected[i] = decision
    while True:
        rejected = []
        for i, decision in selected.items():
            left = i == 0 or i - 1 in selected or regions[i - 1][0][-1] == regions[i - 1][1][-1]
            right = (i + 1 == len(regions) or i + 1 in selected
                     or regions[i + 1][0][0] == regions[i + 1][1][0])
            if not (left and decision["left_context_order"] >= 2
                    or right and decision["right_context_order"] >= 2):
                rejected.append(i)
                decision["reason"] = "weak_external_context"
        if not rejected:
            return [unit for i, (baseline, candidate) in enumerate(regions)
                    for unit in (candidate if i in selected else baseline)]
        for i in rejected:
            del selected[i]


def combine(text, baseline, preferred, raw, support, *, numeric_spans=(), character_orders=None,
            require_left_context=False, require_either_side=False):
    regions = list(blocks(text, baseline, preferred))
    output, decisions = [], []
    for i, (original, candidate) in enumerate(regions):
        if original == candidate:
            output.extend(original)
            continue
        begin, end = original[0][0], original[-1][1]
        new_surfaces = [surface for _, _, surface in candidate]
        parts = [(a, b, tag) for a, b, _, tag in raw if a < end and begin < b]
        new_boundaries = {start for start, _, _ in candidate}
        protected = (any(a < end and begin < b for a, b in numeric_spans)
                     or any(tag[0] in PROTECTED_POS or
                         tag[:2] == ("名詞", "固有名詞") and any(a < pos < b for pos in new_boundaries)
                         for a, b, tag in parts)
                     or any(surface[0].isdecimal() and surface.endswith("日")
                            and NUMBER_LIST_OR_RANGE.search(text[:start])
                            for start, _, surface in candidate))
        counts = [support.units.get(surface, 0) for surface in new_surfaces]
        internal = [support.pairs.get(pair, 0) for pair in pairwise(new_surfaces)]
        # Exterior evidence must come from an agreed neighbor, so it also
        # applies to the final hybrid if adjacent disagreements are rejected.
        exterior = []
        if i == 0:
            exterior.append(support.pairs.get((None, new_surfaces[0]), 0))
        elif regions[i - 1][0] == regions[i - 1][1]:
            exterior.append(support.pairs.get((regions[i - 1][0][-1][2], new_surfaces[0]), 0))
        if i == len(regions) - 1:
            exterior.append(support.pairs.get((new_surfaces[-1], None), 0))
        elif regions[i + 1][0] == regions[i + 1][1]:
            exterior.append(support.pairs.get((new_surfaces[-1], regions[i + 1][0][0][2]), 0))
        changed_orders = None
        if character_orders is not None:
            # At position p, a matched bigram or higher spans the characters on
            # both sides of p in the proposed token sequence.
            old_boundaries = {start for start, _, _ in original}
            changed_orders = [character_orders[p] for p in sorted(old_boundaries ^ new_boundaries)]
        reason = "weak_support"
        if protected:
            reason = "protected_boundary"
        elif (support.dictionary_b_units is not None
              and any(unit not in original and unit[2] not in support.dictionary_b_units for unit in candidate)):
            reason = "not_dictionary_b"
        elif changed_orders is not None:
            if min(changed_orders) >= 2:
                if require_left_context and (character_orders[begin] < 2
                                             or i and output[-1] != regions[i - 1][1][-1]):
                    reason = "weak_left_context"
                else:
                    reason = "character_bigram"
        elif min(counts + internal) >= MIN_EXCERPTS and max(exterior, default=0) >= MIN_EXCERPTS:
            reason = "observed_context"
        elif (len(candidate) == 1 and len(original) >= 2 and counts[0] >= NOMINAL_MERGE_EXCERPTS
              and len(parts) >= 2 and all(tag[0] in NOMINAL_POS for _, _, tag in parts)):
            reason = "attested_nominal_merge"
        output.extend(candidate if reason in {"observed_context", "attested_nominal_merge", "character_bigram"}
                      else original)
        decision = dict(start=begin, end=end, sudachi=[u[2] for u in original], ngram=new_surfaces,
                        unit_excerpts=counts, internal_pair_excerpts=internal,
                        exterior_pair_excerpts=exterior, reason=reason)
        if changed_orders is not None:
            decision["changed_boundary_orders"] = changed_orders
            if require_left_context:
                decision["left_context_order"] = character_orders[begin]
        decisions.append(decision)
    if require_either_side:
        output = require_either_context(regions, decisions, character_orders, support)
    return output, decisions


def propose(text, tokenize, lm, vocabulary, state, *, match_orders=False):
    morphemes = tokenize(text)
    raw = [(m.begin(), m.end(), m.surface(), m.part_of_speech())
           for m in morphemes if m.begin() != m.end()]
    baseline = prepare_units(text, lambda _: morphemes)
    _, numeric_spans = numeric_postprocess(text, baseline, morphemes)
    preferred, score = decode(text, vocabulary.lattice(text, baseline), lm, state)
    orders = None
    if match_orders:
        tokens = " ".join(token for _, _, surface in preferred for token in unit_tokens(surface))
        # KenLM's final score is for EOS, after the last source character.
        orders = [order for _, order, _ in lm.full_scores(tokens)][:-1]
    return dict(text=text, raw=raw, baseline=baseline, preferred=preferred, score=score,
                numeric_spans=sorted(numeric_spans), orders=orders)


def accept(proposal, support, *, character_bigram=False, require_left_context=False,
           require_either_side=False):
    text = proposal["text"]
    raw, baseline, preferred = (proposal[key] for key in ("raw", "baseline", "preferred"))
    orders = proposal["orders"] if character_bigram or require_left_context or require_either_side else None
    hybrid, decisions = combine(text, baseline, preferred, raw, support,
                                numeric_spans=proposal["numeric_spans"],
                                character_orders=orders, require_left_context=require_left_context,
                                require_either_side=require_either_side)
    return dict(text=text, sudachi_b=[entry[:3] for entry in raw], sudachi=baseline,
                ngram=preferred, hybrid=hybrid, ngram_log10_probability=proposal["score"], decisions=decisions)


def compare(text, tokenize, lm, vocabulary, state, support, *, character_bigram=False,
            require_left_context=False, require_either_side=False):
    proposal = propose(text, tokenize, lm, vocabulary, state, match_orders=character_bigram or require_left_context or require_either_side)
    return accept(proposal, support, character_bigram=character_bigram, require_left_context=require_left_context,
                  require_either_side=require_either_side)


def cached_model(directory):
    return {name: digest(directory / name) for name in ("metadata.json", "model.klm", "units.json")}


def cache_proposals(directory, source, output):
    if output.exists():
        raise FileExistsError(output)
    model = load_model(directory, sudachi_proposals=True)
    tokenize = sudachi_b()
    header = dict(version=PROPOSAL_CACHE_VERSION, source_sha256=digest(source), model=cached_model(directory))
    with (TemporaryDirectory(dir=output.parent) as scratch,
          source.open(encoding="utf-8") as rows):
        staged = Path(scratch) / "proposals.jsonl.gz"
        count = 0
        with gzip.open(staged, "wt", encoding="utf-8", compresslevel=3) as target:
            print(json.dumps(header), file=target)
            for line in rows:
                row = json.loads(line)
                text = row.pop("text")
                proposal = propose(text, tokenize, *model, match_orders=True)
                print(json.dumps(dict(source=row, proposal=proposal), ensure_ascii=False, separators=(",", ":")),
                      file=target)
                count += 1
        staged.chmod(0o600)
        os.link(staged, output)
    return dict(header, sentences=count)


def cached_proposals(directory, cache):
    with gzip.open(cache, "rt", encoding="utf-8") as stream:
        header = json.loads(next(stream))
        if header["version"] != PROPOSAL_CACHE_VERSION or header["model"] != cached_model(directory):
            raise ValueError("The proposal cache belongs to a different model or format")
        for line in stream:
            row = json.loads(line)
            proposal = row["proposal"]
            proposal["raw"] = [(start, end, surface, tuple(tag)) for start, end, surface, tag in proposal["raw"]]
            for key in ("baseline", "preferred"):
                proposal[key] = [tuple(unit) for unit in proposal[key]]
            yield row["source"], proposal


def replay_proposals(directory, cache, *, character_bigram=False, require_left_context=False,
                     require_either_side=False):
    support = Support.load(directory)
    for source, proposal in cached_proposals(directory, cache):
        yield dict(source=source, **accept(proposal, support, character_bigram=character_bigram,
                                          require_left_context=require_left_context,
                                          require_either_side=require_either_side))


def add_acceptance_options(parser):
    trial = parser.add_mutually_exclusive_group()
    trial.add_argument("--character-bigram", action="store_true",
                       help="try accepting changes supported by a character bigram or higher")
    trial.add_argument("--character-bigram-left-context", action="store_true",
                       help="also require a character bigram into the changed region")
    trial.add_argument("--character-bigram-either-context", action="store_true",
                       help="also require a character bigram into or out of the changed region")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subcommands = parser.add_subparsers(dest="command", required=True)
    indexing = subcommands.add_parser("index", help="index observed units and pairs in the model's training snapshots")
    indexing.add_argument("model", type=Path)
    indexing.add_argument("inputs", type=Path, nargs="+")
    decoding = subcommands.add_parser("decode", help="compare Sudachi, 6-gram, and hybrid segmentations")
    decoding.add_argument("model", type=Path)
    decoding.add_argument("text", nargs="?")
    add_acceptance_options(decoding)
    cache = subcommands.add_parser("cache", help="cache proposals and match orders for a JSONL sentence draw")
    cache.add_argument("model", type=Path)
    cache.add_argument("source", type=Path)
    cache.add_argument("output", type=Path)
    replay = subcommands.add_parser("replay", help="apply acceptance rules to cached proposals")
    replay.add_argument("model", type=Path)
    replay.add_argument("cache", type=Path)
    add_acceptance_options(replay)
    args = parser.parse_args()
    if args.command == "index":
        units, pairs = index_support(args.model, args.inputs)
        print(json.dumps(dict(units=units, pairs=pairs)))
    elif args.command == "cache":
        print(json.dumps(cache_proposals(args.model, args.source, args.output)))
    elif args.command == "replay":
        for result in replay_proposals(args.model, args.cache, character_bigram=args.character_bigram,
                                       require_left_context=args.character_bigram_left_context,
                                       require_either_side=args.character_bigram_either_context):
            print(json.dumps(result, ensure_ascii=False))
    else:
        model, vocabulary, make_state = load_model(args.model, sudachi_proposals=True)
        tokenize = sudachi_b()
        support = Support.load(args.model)
        for text in input_texts(args.text):
            result = compare(text, tokenize, model, vocabulary, make_state, support,
                             character_bigram=args.character_bigram,
                             require_left_context=args.character_bigram_left_context,
                             require_either_side=args.character_bigram_either_context)
            print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
