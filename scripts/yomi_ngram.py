"""Train a character 6-gram and decode exact-source segmentation with KenLM."""

import argparse
from collections import Counter, defaultdict
from dataclasses import dataclass
import gzip
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

from yomi_segmentation import MERGE_RULE_VERSION, checked_units, prepare_units, sudachi_b, sudachi_versions

ORDER = 6
TOKEN_FORMAT = "hex-code-point/hex-utf8-unit/decimal-index-v1"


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

    def lattice(self, text, proposed=()):
        """Offer corpus units, supplied proposal units, and single-character fallback."""
        extras = {start: surface for start, _, surface in checked_units(text, proposed)} if proposed else {}
        for start, char in enumerate(text):
            choices = {char}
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


def decode(text, lattice, lm, new_state):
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
            tokens = unit_tokens(unit)
            for state, path in positions[start].items():
                successor = state
                score = path.score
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
    decoding.add_argument("--sudachi", action="store_true", help="include the initial Sudachi proposal as candidates")
    segmentation = commands.add_parser("segment", help="prepare initial units for API review")
    segmentation.add_argument("text", nargs="?")
    args = parser.parse_args()

    if args.command == "train":
        print(json.dumps(train(args.inputs, args.output, args.lmplz, args.build_binary, args.memory)))
        return
    if args.command == "decode":
        model, vocabulary, new_state = load_model(args.model, sudachi_proposals=args.sudachi)
        tokenize = sudachi_b() if args.sudachi else None
    else:
        tokenize = sudachi_b()
    for text in input_texts(args.text):
        proposal = prepare_units(text, tokenize) if tokenize is not None else ()
        result = dict(text=text, units=proposal)
        if args.command == "decode":
            units, score = decode(text, vocabulary.lattice(text, proposal), model, new_state)
            result.update(units=units, log10_probability=score)
        print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
