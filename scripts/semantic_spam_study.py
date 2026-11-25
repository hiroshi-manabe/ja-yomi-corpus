"""Bounded, offline inference trial for semantic retrieval of known spam families."""

import argparse
import hashlib
import json
import re
import time
import unicodedata
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from passage_methods import source_fragments
from privacy_context import withheld_fragment_indices
from source_snapshot import REVISION, selected_rows
from spun_text import LAYOUT, SEED_ROWS, VALIDATION_ROWS

TOKENIZER_SHA = "0a94ac9a0a02c067bdef25b72ae9f4ee33f48f552e55988d444f6d25eeb1d062"
MODEL_SHA = "bd07545fa4eb8e7765939536944da1138a7e61441d81633adfa1faf218df6bb1"
LOAN_SEED = 52180446
CASES = (*VALIDATION_ROWS,
         167492779, 31697076, 60617875, 75252292, 75252293, 75252296,
         296341787, 4956940, 257482881, 98596109)
TOPIC_CONTROLS = (24715248, 75651595, 91579995, 391402194, 290027183, 167492768,
                  132294892, 110844063, 132294910, 167492763, 210944510, 75252291,
                  52180457, 98343237, 98343239, 45072897, 238459646, 364125074,
                  284433220, 223941808, 167492764, 238459642, 132294903, 14529686)
TOPIC_WORD = re.compile(r"[一-龯々]{2,}|[ァ-ヺー]{3,}|[A-Za-z]{3,}")


def panels():
    review = Path(__file__).resolve().parents[1] / 'docs/document-cap-review.json'
    original = json.loads(review.read_text())
    return {'seeds': [*SEED_ROWS, LOAN_SEED], 'verified_spam': list(CASES),
            'coherent_same_topic': list(TOPIC_CONTROLS),
            'comparison_previous_usable': sorted(int(r) for r, v in original.items() if set(v['labels']) == {'p'})}


def load_sources(rows):
    rows = sorted(set(rows))
    # Keep adjacent same-shard rows in a single request wherever possible.
    blocks = [rows[i:i+5] for i in range(0, len(rows), 5)]
    with ThreadPoolExecutor(4) as workers:
        return {r: data['text'] for block in workers.map(lambda x: list(selected_rows(x, ('text',))), blocks)
                for r, data in block}


def windows(text):
    parts = list(source_fragments(text))
    private = withheld_fragment_indices(text, parts)
    current = None
    clean = []
    for i, p in enumerate(parts):
        surface = unicodedata.normalize('NFKC', p.text)
        eligible = i not in private and 16 <= len(surface) <= 280 and not LAYOUT.search(surface)
        if not eligible:
            if current:
                clean.append(current)
                current = None
            continue
        if current is not None and current[1] + 1 == i:
            clean.append((current[0], i, current[2] + ' ' + surface))
            current = None
        else:
            current = (i, i, surface)
    if current:
        clean.append(current)
    if not clean:
        return []
    counts = Counter(word for _, _, s in clean for word in TOPIC_WORD.findall(s))
    frequent = {word for word, n in counts.most_common(4) if n >= 3}
    if len(clean) <= 24:
        subset = range(len(clean))
    else:
        # Sample paired neighboring windows so local coherence remains measurable on long pages.
        starts = np.linspace(0, len(clean)-2, 12, dtype=int)
        subset = sorted({j for i in starts for j in (i, i+1)})
    return [(a,b,s,TOPIC_WORD.sub(lambda m: '対象' if m[0] in frequent else m[0], s))
            for i in subset for a,b,s in [clean[i]]]


def checked(path, expected):
    if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
        raise ValueError(f'Pinned model asset digest mismatch for {path.name}')
    return str(path)


class Encoder:
    def __init__(self, directory, *, threads=3):
        import onnxruntime as ort
        from tokenizers import Tokenizer
        self.tokenizer = Tokenizer.from_file(checked(directory / 'tokenizer.json', TOKENIZER_SHA))
        self.tokenizer.enable_truncation(160)
        self.tokenizer.enable_padding(pad_id=self.tokenizer.token_to_id('<pad>'), pad_token='<pad>')
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = threads
        opts.inter_op_num_threads = 1
        self.session = ort.InferenceSession(checked(directory / 'model_int8.onnx', MODEL_SHA),
                                            sess_options=opts, providers=['CPUExecutionProvider'])

    def encode(self, texts):
        vectors = []
        for start in range(0,len(texts),12):
            tokens = self.tokenizer.encode_batch(texts[start:start+12])
            mask = np.array([t.attention_mask for t in tokens], dtype=np.int64)
            ids = np.array([t.ids for t in tokens], dtype=np.int64)
            hidden, = self.session.run(None, {'input_ids': ids, 'attention_mask': mask})
            pooled = (hidden * mask[:,:,None]).sum(axis=1) / mask.sum(axis=1)[:,None]
            vectors.extend(pooled / np.linalg.norm(pooled, axis=1, keepdims=True))
        return np.asarray(vectors)


def matched_three(source, target):
    """Match three distinct windows within a single seed document, without duplicate witnesses."""
    if min(len(source),len(target)) < 3:
        return 0.0
    scores = source @ target.T
    values = []
    for _ in range(3):
        a,b = np.unravel_index(np.argmax(scores), scores.shape)
        values.append(scores[a,b])
        scores[a,:] = -2
        scores[:,b] = -2
    return float(np.mean(values))


def run(directory):
    groups = panels()
    rows = sorted(set().union(*groups.values()))
    src = load_sources(rows)
    spans = {r: windows(src[r]) for r in rows}
    del src
    encoder = Encoder(directory)
    distinct = list(dict.fromkeys(s for batch in spans.values() for _,_,one,two in batch for s in (one,two)))
    start = time.perf_counter()
    matrix = encoder.encode(distinct)
    elapsed = time.perf_counter()-start
    encoded = dict(zip(distinct, matrix))
    output = {}
    unscored = Counter()
    for section, source_ids in groups.items():
        if section == 'seeds':
            continue
        for r in source_ids:
            target = spans[r]
            if not target:
                unscored[section] += 1
                continue
            entry = {'pool':section, 'windows':len(target)}
            output[r] = entry
            for tag, view in [('raw',2),('masked',3)]:
                vectors = np.array([encoded[w[view]] for w in target])
                close = [float(np.dot(a,b)) for a,b,wa,wb in zip(vectors, vectors[1:], target, target[1:])
                         if wb[0] <= wa[1]+2]
                entry[tag+'_local'] = round(float(np.median(close)),4) if close else None
                scores = {seed:matched_three(vectors,np.array([encoded[w[view]] for w in spans[seed]]))
                          for seed in groups['seeds']}
                entry[tag+'_five'] = round(max(scores[s] for s in SEED_ROWS),4)
                entry[tag+'_loan'] = round(scores[LOAN_SEED],4)
                entry[tag+'_six'] = round(max(scores.values()),4)
                entry[tag+'_nearest'] = max(scores,key=scores.get)
    return {'revision':REVISION, 'tokenizer_sha256':TOKENIZER_SHA, 'model_sha256':MODEL_SHA,
            'training_rows':groups['seeds'], 'distinct_snippets':len(distinct),
            'pages_without_public_windows':dict(unscored),
            'windows_per_seed':{r:len(spans[r]) for r in groups['seeds']}, 'scores':output}, elapsed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--model-dir', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    results, elapsed = run(args.model_dir)
    args.output.write_text(json.dumps(results,indent=2)+'\n')
    print(f'{results["distinct_snippets"]} distinct snippets encoded in {elapsed:.1f} seconds')


if __name__ == '__main__':
    main()
