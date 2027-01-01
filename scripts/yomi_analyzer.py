"""Offline Japanese analysis. See docs/offline-analyzer.md for modes and examples."""
from collections.abc import Iterable, Iterator
from functools import cache, lru_cache
from hashlib import file_digest, sha256
from importlib.resources import files
import json
from pathlib import Path
import sys
from typing import NamedTuple
import unicodedata

from sudachipy import Dictionary, SplitMode, sudachipy

from bccwj_ruby import dictionary_readings
import yomi_b_candidates
import yomi_learned_boundaries
from yomi_lexicon import annotation_dictionary
from yomi_local_readings import local_reading_row, prepared_readings
import yomi_reading_classifier
from yomi_reading_pilot import sudachi_baseline_metadata
import yomi_reading_rules
from yomi_segmentation import prepare_annotation, sudachi_versions


class Token(NamedTuple):
    """A snapshot of one original Sudachi B morpheme, including zero-width expansions."""
    start: int
    end: int
    surface: str
    reading: str
    pos: tuple[str, ...]
    dictionary_form: str
    pos_id: int
    is_oov: bool
    dictionary_id: int


class Unit(NamedTuple):
    start: int
    end: int
    surface: str
    reading: str | None
    tokens: tuple[Token, ...]
    method: str


class Span(NamedTuple):
    start: int
    end: int
    surface: str
    reading: str | None = None


class Change(NamedTuple):
    """Both sides cover the same text. Boundary rules run before reading assignment."""
    stage: str
    rule: str
    before: tuple[Span, ...]
    after: tuple[Span, ...]


class Analysis(NamedTuple):
    text: str
    tokens: tuple[Token, ...]
    prepared_units: tuple[Unit, ...]
    units: tuple[Unit, ...]
    events: tuple[Change, ...]
    config_id: str


class AnalysisError(Exception):
    """A failed batch input. The original exception is available as __cause__."""

    def __init__(self, index, error):
        self.index = index
        # Keep the constructor arguments serializable across worker processes.
        super().__init__(index, str(error))

    def __str__(self):
        return f"Input {self.index}: {self.args[1]}"


class _Trace:
    def __init__(self, text):
        self.text = text
        self.events = []

    def boundaries(self, rule, before, after):
        # Advance to the next shared cut. This also handles shifted boundaries.
        i = j = 0
        while i < len(before):
            a, b = i, j
            while before[i][1] != after[j][1]:
                if before[i][1] < after[j][1]:
                    i += 1
                else:
                    j += 1
            i += 1
            j += 1
            if i - a > 1 or j - b > 1:
                self.events.append(Change("boundary", rule, tuple(Span(*u) for u in before[a:i]),
                                          tuple(Span(*u) for u in after[b:j])))

    def readings(self, rule, before, after):
        for a, b in sorted(before.keys() | after.keys()):
            start = Span(a, b, self.text[a:b], before.get((a, b)))
            end = start._replace(reading=after.get((a, b)))
            if start != end:
                self.events.append(Change("reading", rule, (start,), (end,)))

    def numeric(self, rule, before, after):
        def spans(records):
            return tuple(Span(*u["span"], u["surface"], u["reading"]) for u in records)

        self.events.append(Change("numeric", rule, spans(before), spans(after)))


def _tokens(morphemes):
    return tuple(Token(m.begin(), m.end(), m.surface(), m.reading_form(), m.part_of_speech(),
                       m.dictionary_form(), m.part_of_speech_id(), m.is_oov(), m.dictionary_id())
                 for m in morphemes)


def _link(tokens, records):
    """Map by overlap. A split token can contribute to several consecutive units."""
    i = 0
    for start, end, surface, reading, method in records:
        j = i
        while j < len(tokens):
            token = tokens[j]
            # Sudachi can expand one character into multiple tokens, e.g. ㍿.
            if token.start >= end and token.end > end:
                break
            j += 1
        yield Unit(start, end, surface, reading, tokens[i:j], method)
        i = j - 1 if j and tokens[j - 1].end > end else j


def _method(record):
    if record.get("one_day_duration"):
        return "is_one_day_duration"
    if record.get("fixed_reading"):
        return "range_day_readings"
    if "number" in record:
        return "prepared" if record["reading"] is not None else "missing"
    return record["method"]


def _local(text, tokenizer, lookup, *, tuned, boundary_tuned, dictionary=None, trace=None):
    tokens = tokenizer.tokenize(text, SplitMode.B)
    prepared = prepare_annotation(text, lambda _: tokens, tuned=boundary_tuned, dictionary=dictionary,
                                  trace=trace.boundaries if trace else None)
    prepared["sudachi_meta"] = sudachi_baseline_metadata(text, tokens, tokenizer)
    baseline = prepared_readings(prepared, lookup, tuned=tuned, dictionary=dictionary,
                                 trace=trace.readings if trace else None)
    row, _ = local_reading_row(text, prepared, baseline, dictionary=dictionary, trace=trace)
    return tokens, prepared["units"], baseline, row["units"]


def analyze_spans(text, tokenizer, lookup, *, tuned=True, dictionary=None):
    """The original benchmark interface, without the cost of building public snapshots."""
    *_, units = _local(text, tokenizer, lookup, tuned=tuned, boundary_tuned=tuned, dictionary=dictionary)
    return {tuple(u["span"]): u["reading"] for u in units}


def _digest(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def _fingerprint(reviewed):
    """Hash inputs, not absolute paths, git status, or timestamps in compiled dictionaries."""
    root = Path(__file__).resolve().parents[1]
    code = """yomi_analyzer yomi_local_readings yomi_local_defaults yomi_learned_boundaries
              yomi_segmentation yomi_reading_pilot yomi_reading_review yomi_reading_rules
              yomi_reading_classifier yomi_alphabet_intake yomi_optional_readings yomi_kanji_variants
              yomi_numeric_readings yomi_compound_readings yomi_boundary_joins yomi_lexicon
              yomi_sudachi_core bccwj_manual_cleanup bccwj_full_b bccwj_benchmark_alignment bccwj_ruby"""
    data = """reviewed.json sudachi-reading-corrections.tsv sudachi-excluded-headwords.txt
              boundary-joins.json dictionary-boundary-joins.json compound-reading-defaults.tsv
              sudachi-middle-dot-words.txt kaomoji-myon-bodies.txt kaomoji-myon-gestures.txt"""
    inputs = {**sudachi_versions(), "python": sys.version.split()[0], "unicode": unicodedata.unidata_version,
              "native": _digest(Path(sudachipy.__file__)), "reviewed": reviewed,
              "core": _digest(files("sudachidict_core") / "resources" / "system.dic")}
    for resource in (files("sudachipy") / "resources").iterdir():
        if resource.name.endswith((".def", ".json")):
            inputs[resource.name] = _digest(resource)
    if reviewed:
        code += " yomi_dictionary_registration yomi_b_candidates yomi_sudachi_potentials"
        data += """ sudachi-b-unit-overrides.tsv sudachi-cost-adjustments.tsv sudachi-noun-supplement.tsv
                    registration-templates.json sudachi-reviewed-b.tsv"""
        inputs["b_splits"] = {k: v for k, v in yomi_b_candidates.b_decisions().items() if len(v) > 1}
    for name in code.split():
        inputs[name] = _digest(root / "scripts" / (name + ".py"))
    for name in data.split():
        path = root / "lexicon" / name
        inputs[name] = _digest(path) if path.is_file() else None
    return sha256(json.dumps(inputs, sort_keys=True).encode()).hexdigest()


@cache
def _model_digest(path, load):
    # The model loaders cache their tables for the life of a worker. Pin the
    # digest at load time too. Training/export needs none of these files.
    load()
    return _digest(path)


class Analyzer:
    """Create once per worker. The Sudachi tokenizer belongs to that worker."""

    def __init__(self, *, reviewed=True):
        if not isinstance(reviewed, bool):
            raise TypeError("reviewed must be a bool")
        self._variant = "reviewed" if reviewed else "core"
        self._dictionary = annotation_dictionary() if reviewed else Dictionary(dict="core")
        self._tokenizer = self._dictionary.create(SplitMode.B)
        self._lookup = lru_cache(maxsize=50000)(lambda word, d=self._dictionary: dictionary_readings(word, d))
        self._fingerprint = _fingerprint(reviewed)
        self._configs = {}

    def config_id(self, *, level="tuned", boundary_tuned=None):
        """Identify the local data, code and prediction settings, independent of tracing."""
        if level not in ("raw", "untuned", "tuned"):
            raise ValueError("level must be 'raw', 'untuned' or 'tuned'")
        if boundary_tuned is not None and (level == "raw" or not isinstance(boundary_tuned, bool)):
            raise ValueError("boundary_tuned must be a bool and only applies to postprocessed modes")
        learned = level == "tuned" if boundary_tuned is None else boundary_tuned
        mode = "raw" if level == "raw" else f"{level}-b{int(learned)}"
        if mode not in self._configs:
            digest = sha256(self._fingerprint.encode())
            if learned:
                digest.update(_model_digest(yomi_learned_boundaries.MODEL, yomi_learned_boundaries.rules).encode())
            if level == "tuned":
                digest.update(_model_digest(yomi_reading_rules.SOURCE, yomi_reading_rules.rules).encode())
                digest.update(_model_digest(yomi_reading_classifier.SOURCE, yomi_reading_classifier.model).encode())
            self._configs[mode] = f"yomi-1:{self._variant}:{mode}:{digest.hexdigest()}"
        return self._configs[mode]

    def analyze(self, text: str, *, level="tuned", boundary_tuned=None, explain=False) -> Analysis:
        """Analyze one string. Offsets index the input in Python characters, end exclusive."""
        if not isinstance(text, str):
            raise TypeError("text must be a string")
        identity = self.config_id(level=level, boundary_tuned=boundary_tuned)
        if level == "raw":
            tokens = _tokens(self._tokenizer.tokenize(text, SplitMode.B))
            units = tuple(Unit(t.start, t.end, t.surface, t.reading, (t,), "sudachi_b") for t in tokens)
            return Analysis(text, tokens, units, units, (), identity)
        tuned = level == "tuned"
        trace = _Trace(text) if explain else None
        raw, layout, baseline, records = _local(
            text, self._tokenizer, self._lookup, tuned=tuned, dictionary=self._dictionary,
            boundary_tuned=tuned if boundary_tuned is None else boundary_tuned, trace=trace)
        tokens = _tokens(raw)
        prepared = tuple(_link(tokens, ((a, b, s, baseline.get((a, b)), "prepared") for a, b, s in layout)))
        units = tuple(_link(tokens, ((*r["span"], r["surface"], r["reading"], _method(r)) for r in records)))
        return Analysis(text, tokens, prepared, units, tuple(trace.events) if trace else (), identity)

    def analyze_many(self, texts: Iterable[str], *, level="tuned", boundary_tuned=None,
                     explain=False) -> Iterator[Analysis]:
        """Consume lazily, stopping on the first failure with a zero-based input index."""
        self.config_id(level=level, boundary_tuned=boundary_tuned)
        for index, text in enumerate(texts):
            try:
                result = self.analyze(text, level=level, boundary_tuned=boundary_tuned, explain=explain)
            except Exception as exc:
                raise AnalysisError(index, exc) from exc
            yield result

    def analyze_spans(self, text: str, *, tuned=True) -> dict[tuple[int, int], str | None]:
        """Fast path for the benchmark with both tuning switches set together."""
        return analyze_spans(text, self._tokenizer, self._lookup, tuned=tuned, dictionary=self._dictionary)
