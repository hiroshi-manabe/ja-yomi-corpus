"""Detect weak sentence adjacency corroborated by lexical recurrence in public original text."""

from collections import Counter
from pathlib import Path
import hashlib
import json
from importlib import metadata
import re
import unicodedata

import numpy as np
from passage_methods import source_fragments
from privacy_context import withheld_fragment_indices

MODEL_REVISION = "4180cde312d4f516e375e069320c8d163985d991"
MODEL_SHA = "c60c182fc66d723c1f45816b827f22fbbb2e759fe32daf9e66499c28b2c15f4e"
TOKENIZER_SHA = "5f8dbff1c12ebb070e929ef780592bdc3ce7ba0a01c45692144b678d6833a5ab"
TERM = re.compile(r"[一-龯々]{2,}|[ァ-ヺー]{3,}|[A-Za-z][A-Za-z0-9-]{2,}")
GRAMMAR = re.compile(r"[ぁ-ゔ]{1,5}$")
CONTENT = re.compile(r"[一-龯々ァ-ヺA-Za-z]")
HIRAGANA = re.compile(r"[ぁ-ゔ]")
FORMAT = re.compile(r"https?://|[|]{2,}|<[/a-zA-Z]|[{}]{2,}")


class LanguageModel:
    def __init__(self, directory):
        from tokenizers import Tokenizer
        import onnxruntime as ort

        paths = []
        for name, digest in [
            ("decoder_model_quantized.onnx", MODEL_SHA),
            ("tokenizer.json", TOKENIZER_SHA),
        ]:
            path = Path(directory) / name
            if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
                raise ValueError("Unrecognized LM or tokenizer")
            paths.append(str(path))
        self.tokenizer = Tokenizer.from_file(paths[1])
        self.bos = self.tokenizer.token_to_id("<s>")
        self.pad = self.tokenizer.token_to_id("[PAD]")
        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        options.inter_op_num_threads = 1
        self.session = ort.InferenceSession(
            paths[0], sess_options=options, providers=["CPUExecutionProvider"]
        )
        tokens = [
            (self.tokenizer.id_to_token(i) or "").lstrip("▁")
            for i in range(self.tokenizer.get_vocab_size())
        ]
        self.grammar = np.array([bool(GRAMMAR.fullmatch(s)) for s in tokens])
        self.content = np.array([bool(CONTENT.search(s)) for s in tokens])

    def losses(self, seqs):
        output = []
        for start in range(0, len(seqs), 3):
            chunk = seqs[start : start + 3]
            length = max(len(x) for x in chunk)
            ids = np.full((len(chunk), length), self.pad, dtype=np.int64)
            mask = np.zeros_like(ids)
            for i, seq in enumerate(chunk):
                ids[i, : len(seq)] = seq
                mask[i, : len(seq)] = 1
            (logits,) = self.session.run(["logits"], {"input_ids": ids, "attention_mask": mask})
            for i, seq in enumerate(chunk):
                scores = logits[i, : len(seq) - 1]
                maxima = scores.max(axis=1)
                norm = np.log(np.exp(scores - maxima[:, None]).sum(axis=1)) + maxima
                output.append(norm - scores[np.arange(len(seq) - 1), seq[1:]])
        return output

    def losses_at(self, seqs, starts, widths):
        """Return token log losses only at each requested consecutive prediction range."""
        output = []
        for start in range(0, len(seqs), 3):
            chunk = seqs[start : start + 3]
            ids = np.full((len(chunk), max(map(len, chunk))), self.pad, dtype=np.int64)
            mask = np.zeros_like(ids)
            for i, seq in enumerate(chunk):
                ids[i, : len(seq)] = seq
                mask[i, : len(seq)] = 1
            (logits,) = self.session.run(["logits"], {"input_ids": ids, "attention_mask": mask})
            for i, seq in enumerate(chunk):
                a = starts[start + i]
                b = a + widths[start + i]
                scores = logits[i, a:b]
                maxima = scores.max(axis=1)
                norm = np.log(np.exp(scores - maxima[:, None]).sum(axis=1)) + maxima
                output.append(norm - scores[np.arange(b - a), seq[a + 1 : b + 1]])
        return output


def passages(text):
    parts = list(source_fragments(text))
    hidden = withheld_fragment_indices(text, parts)
    result = []
    for i, p in enumerate(parts):
        s = unicodedata.normalize("NFKC", p.text)
        if (
            i not in hidden
            and 12 <= len(s) <= 240
            and len(HIRAGANA.findall(s)) >= 4
            and not FORMAT.search(s)
        ):
            result.append((i, s))
    return result


def structured(lines):
    terms = [TERM.findall(s) for _, s in lines]
    counts = Counter(w for line in terms for w in set(line))
    counts = Counter({w: c for w, c in counts.items() if c >= 2})
    top = sorted(counts, key=lambda w: (-counts[w], w))[:4]
    n = len(terms)
    return {
        "repeat_within": sum(len(ws) != len(set(ws)) for ws in terms) / n,
        "repeat_top_within": sum(any(ws.count(w) >= 2 for w in top) for ws in terms) / n,
        "two_top": sum(len(set(ws) & set(top)) >= 2 for ws in terms) / n,
        "top_coverage": max(counts.values(), default=0) / n,
    }


CALIBRATION_SHA = "bd1511d1b12e4191736698459e2c8faa355c755b9d3e8130ca9bb32ffbef57ef"
VERSIONS = {"onnxruntime": "1.23.2", "tokenizers": "0.21.4", "numpy": "1.26.4"}


def calibration():
    raw = Path(__file__).with_name("fluency_calibration.json").read_bytes()
    if hashlib.sha256(raw).hexdigest() != CALIBRATION_SHA:
        raise ValueError("Unexpected fluency calibration")
    return json.loads(raw)


CALIBRATION = None


def parameters():
    global CALIBRATION
    if CALIBRATION is None:
        CALIBRATION = calibration()
    return CALIBRATION


def configuration(directory):
    expected = {"decoder_model_quantized.onnx": MODEL_SHA, "tokenizer.json": TOKENIZER_SHA}
    for name, digest in expected.items():
        if hashlib.sha256((Path(directory) / name).read_bytes()).hexdigest() != digest:
            raise ValueError("Unexpected causal LM asset")
    runtime = {name: metadata.version(name) for name in VERSIONS}
    if runtime != VERSIONS:
        raise ValueError("Unexpected causal LM inference runtime")
    return {
        "revision": MODEL_REVISION,
        "assets_sha256": expected,
        "calibration_sha256": CALIBRATION_SHA,
        "runtime": runtime,
    }


def eligible_pairs(lines):
    positions = [j for j in range(1, len(lines)) if lines[j][0] == lines[j - 1][0] + 1]
    if len(positions) > 9:
        positions = [positions[i] for i in np.linspace(0, len(positions) - 1, 9, dtype=int)]
    return positions


def candidate_lines(text):
    lines = passages(text)
    if len(lines) < 3 or len(eligible_pairs(lines)) < 2:
        return []
    scores = structured(lines)
    params = parameters()
    scales = params["scales"]
    repeat = max(
        (round(scores[k], 5) - scales[k][0]) / scales[k][1]
        for k in ("repeat_top_within", "two_top", "top_coverage")
    )
    return lines if repeat > params["cutoff"] else []


def cheap_candidate(text):
    return bool(candidate_lines(text))


def context_pairs(lines, tokenizer):
    index = eligible_pairs(lines)
    encoded = {}

    def ids(j):
        if j not in encoded:
            encoded[j] = tokenizer.encode(lines[j][1], add_special_tokens=False).ids
        return encoded[j]

    pairs = []
    for j in index:
        center = ids(j)[:60]
        if center and tokenizer.id_to_token(center[0]) == "▁":
            center = center[1:]
        if len(center) >= 3:
            pairs.append((ids(j - 1)[-28:], ids((j + len(lines) // 2) % len(lines))[-28:], center))
    return pairs


def score_pairs(model, pairs, short):
    seqs = []
    starts = []
    widths = []
    for real, alternative, center in pairs:
        for prefix in (real, alternative):
            seqs.append([model.bos] + prefix + (center[:8] if short else center))
            starts.append(len(prefix))
            widths.append(min(8, len(center)))
    values = model.losses_at(seqs, starts, widths)
    return float(
        np.median([float((values[i + 1] - values[i]).mean()) for i in range(0, len(values), 2)])
    )


def decision(value):
    params = parameters()
    median, width = params["scales"]["adjacency"]
    return (median - round(value, 5)) / width > params["cutoff"]


class Gate:
    def __init__(self, model):
        self.model = model

    def score(self, lines):
        pairs = context_pairs(lines, self.model.tokenizer)
        if len(pairs) < 2:
            return None
        # Dynamic int8 scales depend on all input positions, even when the
        # predicted prefix is causal. Keep the original 3-sequence full batches.
        return score_pairs(self.model, pairs, False)

    def flags(self, text):
        lines = candidate_lines(text)
        if not lines:
            return False
        score = self.score(lines)
        return score is not None and decision(score)


def from_directory(directory):
    configuration(directory)
    return Gate(LanguageModel(directory))
