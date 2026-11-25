"""Train a character 6-gram and decode exact-source segmentation with KenLM."""

import argparse
from collections import Counter, defaultdict
from dataclasses import dataclass
import gzip
from hashlib import sha256
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

from yomi_segmentation import MERGE_RULE_VERSION, NUMBER_CHARACTER, checked_units, prepare_units, sudachi_b, sudachi_b_tags, sudachi_versions

ORDER = 6
TOKEN_FORMAT = "hex-code-point/hex-utf8-unit/decimal-index-v1"
DICTIONARY_POLICIES = ("native-unk", "length", "pos-length", "fragment-repair", "guarded-fragments")
DICTIONARY_MAX_LENGTH = 12
LATIN_LETTER = re.compile(r"[A-Za-zＡ-Ｚａ-ｚ]")
KATAKANA_LETTER = re.compile(r"[ァ-ヺヽヾーｦ-ﾟ]")


def unit_tokens(unit):
    """Represent literal spaces, slashes, and all other characters safely for KenLM."""
    surface = unit.encode("utf-8").hex()
    return tuple(f"{ord(character):x}/{surface}/{index}" for index, character in enumerate(unit))


def digest(path):
    with path.open("rb") as stream:
        return sha256_stream(stream)


def sha256_stream(stream):
    hashed = sha256()
    for data in iter(lambda: stream.read(1024 * 1024), b""):
        hashed.update(data)
    return hashed.hexdigest()


def snapshot_units(path, tokenize):
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8") as records:
        for number, line in enumerate(records, 1):
            if not line.strip():
                continue
            try:
                record = json.loads(line)
                text = record["text"]
                if not isinstance(text, str) or not text:
                    raise ValueError("Every record needs nonempty source text")
                if "units" in record:
                    units = checked_units(text, record["units"])
                else:
                    units = prepare_units(text, tokenize, record.get("b_units"))
            except (KeyError, TypeError, ValueError) as error:
                raise ValueError(f"{path}:{number}: {error}") from error
            yield number, record, units


def write_training(inputs, stream, tokenize):
    vocabulary = set()
    snapshots = []
    cache = {}
    for path in inputs:
        stats = Counter()
        for _, record, units in snapshot_units(path, tokenize):
            if "units" in record:
                stats["accepted_boundaries"] += 1
            encoded = []
            for _, _, surface in units:
                if surface not in cache:
                    cache[surface] = unit_tokens(surface)
                encoded.extend(cache[surface])
                vocabulary.add(surface)
            stream.write(" ".join(encoded) + "\n")
            stats.update(records=1, characters=len(encoded), units=len(units))
        snapshots.append(dict(file=path.name, sha256=digest(path), **stats))
    if not vocabulary:
        raise ValueError("Training requires at least one sentence")
    return vocabulary, snapshots


def train(inputs, output, lmplz, build_binary, memory):
    if output.exists():
        raise FileExistsError(f"Model output already exists: {output}")
    tools = {}
    for name, command in (("lmplz", lmplz), ("build_binary", build_binary)):
        executable = shutil.which(command)
        if executable is None:
            raise FileNotFoundError(f"KenLM executable unavailable: {command}")
        tools[name] = Path(executable).resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".yomi-ngram-", dir=output.parent) as scratch:
        work = Path(scratch)
        model = work / "model"
        model.mkdir(mode=0o700)
        training = work / "training.txt"
        arpa = work / "model.arpa"
        with training.open("w", encoding="utf-8", newline="\n") as stream:
            vocabulary, snapshots = write_training(inputs, stream, sudachi_b())
        with training.open("rb") as source, arpa.open("wb") as target:
            subprocess.run([tools["lmplz"], "-o", str(ORDER), "-S", memory,
                            "-T", work, "--discount_fallback"],
                           stdin=source, stdout=target, check=True)
        subprocess.run([tools["build_binary"], "trie", arpa, model / "model.klm"], check=True)
        (model / "units.json").write_text(json.dumps(sorted(vocabulary), ensure_ascii=False) + "\n",
                                          encoding="utf-8")
        metadata = dict(order=ORDER, token_format=TOKEN_FORMAT, merge_rule_version=MERGE_RULE_VERSION,
                        sudachi=sudachi_versions(), snapshots=snapshots, vocabulary_units=len(vocabulary),
                        executables_sha256={name: digest(path) for name, path in tools.items()})
        (model / "metadata.json").write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
        model.rename(output)
    return metadata


class UnitVocabulary:
    def __init__(self, surfaces):
        by_first = defaultdict(set)
        self.surfaces = frozenset(surfaces)
        for surface in self.surfaces:
            by_first[surface[0]].add(len(surface))
        self.lengths = {first: sorted(lengths) for first, lengths in by_first.items()}

    def lattice(self, text, proposed=(), *, additional=None):
        """Offer corpus units, supplied proposal units, and single-character fallback."""
        extras = {start: surface for start, _, surface in checked_units(text, proposed)} if proposed else {}
        for start, char in enumerate(text):
            choices = {char}
            if additional is not None:
                choices.update(additional[start])
            if start in extras:
                choices.add(extras[start])
            for length in self.lengths.get(char, ()):
                end = start + length
                if end > len(text):
                    break
                surface = text[start:end]
                if surface in self.surfaces:
                    choices.add(surface)
            yield tuple(sorted(choices, key=lambda unit: (-len(unit), unit)))


@dataclass
class Hypothesis:
    score: float
    start: int
    previous: object


def decode(text, lattice, lm, new_state, *, fallback_scores=None):
    """Exact Viterbi over source positions and opaque KenLM states."""
    positions = [{} for _ in range(len(text) + 1)]
    initial = new_state()
    lm.BeginSentenceWrite(initial)
    positions[0][initial] = Hypothesis(0.0, 0, None)

    for start, candidates in enumerate(lattice):
        if start >= len(text):
            raise ValueError("Lattice has more positions than the source")
        for unit in dict.fromkeys(candidates):
            if not unit or not text.startswith(unit, start):
                raise ValueError(f"Invalid candidate at character {start}: {unit!r}")
            end = start + len(unit)
            fallback = fallback_scores.get((start, unit)) if fallback_scores is not None else None
            tokens, bonus = fallback if fallback is not None else (unit_tokens(unit), 0)
            for state, path in positions[start].items():
                successor = state
                score = path.score + bonus
                for token in tokens:
                    # Use separate output states. Any state stored in a map remains immutable.
                    result = new_state()
                    score += lm.BaseScore(successor, token, result)
                    successor = result
                best = positions[end].get(successor)
                if best is None or score > best.score:
                    positions[end][successor] = Hypothesis(score, start, state)
    if not positions[-1]:
        raise ValueError("No permitted segmentation covers the source")
    final_score, state = max(
        ((p.score + lm.BaseScore(s, "</s>", new_state()), s) for s, p in positions[-1].items()),
        key=lambda candidate: candidate[0],
    )
    end = len(text)
    units = []
    while end:
        entry = positions[end][state]
        units.append((entry.start, end, text[entry.start:end]))
        end, state = entry.start, entry.previous
    units.reverse()
    return units, final_score


def dictionary_candidates(text, vocabulary, tags):
    """Find training-unseen dictionary B units without a Sudachi tokenization."""
    candidates = [{} for _ in text]
    for start, units in enumerate(candidates):
        for end in range(start + 1, min(len(text), start + DICTIONARY_MAX_LENGTH) + 1):
            if text[end - 1].isspace():
                break
            surface = text[start:end]
            if len(surface) >= 2 and surface not in vocabulary.surfaces and (parts := tags(surface)):
                units[surface] = parts
    return candidates


def dictionary_pos_bonus(tags):
    bonuses = {
        ("名詞", "固有名詞"): 0.35,
        ("名詞", "普通名詞"): 0.15,
    }
    return max(bonuses.get(tag[:2], -0.65) for tag in tags)


def guarded_dictionary_span(text, start, end, tags):
    if not any(tag[:2] in {("名詞", "普通名詞"), ("名詞", "固有名詞")} for tag in tags):
        return False
    if any(char.isdecimal() for char in text[start:end]):
        return False
    if start and text[start] in "年月日時分秒週" and NUMBER_CHARACTER.fullmatch(text[start - 1]):
        return False
    for pattern in (LATIN_LETTER, KATAKANA_LETTER):
        if start and pattern.fullmatch(text[start - 1]) and pattern.fullmatch(text[start]):
            return False
        if end < len(text) and pattern.fullmatch(text[end - 1]) and pattern.fullmatch(text[end]):
            return False
    return True


def decode_with_dictionary(text, vocabulary, candidates, lm, state, policy, *, raw=None):
    """Score unseen dictionary units by reusing known token emissions."""
    emissions = None
    if policy in {"fragment-repair", "guarded-fragments"}:
        if raw is None:
            raw, _ = decode(text, vocabulary.lattice(text), lm, state)
        spans = {start: (end, surface) for start, end, surface in raw}
        boundaries = spans.keys() | {len(text)}
        emissions = {}
        filtered = [{} for _ in text]
        for start in spans:
            for surface, tags in candidates[start].items():
                end = start + len(surface)
                if end not in boundaries:
                    continue
                if policy == "guarded-fragments" and not guarded_dictionary_span(text, start, end, tags):
                    continue
                parts = [spans[i][1] for i in range(start, end) if i in spans]
                if len(parts) > 1 and any(len(part) == 1 for part in parts):
                    filtered[start][surface] = tags
                    emissions[start, surface] = tuple(token for part in parts for token in unit_tokens(part))
        candidates = filtered
    scores = None
    if policy != "native-unk":
        scores = {}
        for start, units in enumerate(candidates):
            for surface, tags in units.items():
                bonus = 0.35 * min(3, len(surface) - 1)
                if policy != "length":
                    bonus += dictionary_pos_bonus(tags)
                tokens = (emissions[start, surface] if emissions is not None
                          else tuple(unit_tokens(char)[0] for char in surface))
                scores[start, surface] = (tokens, bonus)
    units, score = decode(text, vocabulary.lattice(text, additional=candidates),
                          lm, state, fallback_scores=scores)
    added = [(start, end, surface) for start, end, surface in units if surface in candidates[start]]
    return units, score, added


def load_model(directory, *, sudachi_proposals=False):
    import kenlm

    metadata = json.loads((directory / "metadata.json").read_text(encoding="utf-8"))
    if metadata["order"] != ORDER or metadata["token_format"] != TOKEN_FORMAT:
        raise ValueError("Unsupported N-gram model format or order")
    if sudachi_proposals and (metadata["merge_rule_version"] != MERGE_RULE_VERSION
                             or metadata["sudachi"] != sudachi_versions()):
        raise ValueError("The model and the current Sudachi proposal rules differ. Use a matching model.")
    model = kenlm.Model(str(directory / "model.klm"))
    if model.order != ORDER:
        raise ValueError(f"Expected a {ORDER}-gram model, found order {model.order}")
    vocabulary = UnitVocabulary(json.loads((directory / "units.json").read_text(encoding="utf-8")))
    return model, vocabulary, kenlm.State


def input_texts(text):
    if text is not None:
        yield text
    else:
        yield from (line.rstrip("\r\n") for line in sys.stdin)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    training = commands.add_parser("train", help="train from JSONL or gzip-compressed JSONL snapshots")
    training.add_argument("output", type=Path)
    training.add_argument("inputs", type=Path, nargs="+")
    training.add_argument("--lmplz", default="lmplz")
    training.add_argument("--build-binary", default="build_binary")
    training.add_argument("--memory", default="512M")
    decoding = commands.add_parser("decode", help="decode one sentence or one sentence per input line")
    decoding.add_argument("model", type=Path)
    decoding.add_argument("text", nargs="?")
    sources = decoding.add_mutually_exclusive_group()
    sources.add_argument("--sudachi", action="store_true", help="include the initial Sudachi proposal as candidates")
    sources.add_argument("--dictionary-fallback", choices=DICTIONARY_POLICIES,
                         help="try training-unseen B units from the Sudachi dictionary")
    segmentation = commands.add_parser("segment", help="prepare initial units for API review")
    segmentation.add_argument("text", nargs="?")
    args = parser.parse_args()

    if args.command == "train":
        print(json.dumps(train(args.inputs, args.output, args.lmplz, args.build_binary, args.memory)))
        return
    if args.command == "decode":
        model, vocabulary, new_state = load_model(args.model, sudachi_proposals=args.sudachi)
        tokenize = sudachi_b() if args.sudachi else None
        tags = sudachi_b_tags() if args.dictionary_fallback else None
    else:
        tokenize = sudachi_b()
    for text in input_texts(args.text):
        proposal = prepare_units(text, tokenize) if tokenize is not None else ()
        result = dict(text=text, units=proposal)
        if args.command == "decode":
            if tags is None:
                units, score = decode(text, vocabulary.lattice(text, proposal), model, new_state)
                result.update(units=units, log10_probability=score)
            else:
                candidates = dictionary_candidates(text, vocabulary, tags)
                units, score, added = decode_with_dictionary(text, vocabulary, candidates, model, new_state,
                                                             args.dictionary_fallback)
                result.update(units=units, trial_score=score, dictionary_fallback_units=added)
        print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
