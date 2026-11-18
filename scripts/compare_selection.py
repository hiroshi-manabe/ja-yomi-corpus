"""Compare selection methods on paired documents and a fresh block holdout."""

import argparse
import json
import random
from collections import Counter
from itertools import groupby

import fineweb_pilot as source
from kana_balance import katakana_runs
from passage_methods import evaluate_document, source_fragments
from privacy_screen import private_spans, public_fragment_mask
from template_index import TemplateIndex
from thinning_pilot import KANA, MARKERS


SEED = 2026111913
WIDTH = 64
BLOCKS = 24


def frames():
    paired = random.Random(source.SEED).sample(range(source.POPULATION), source.SAMPLE_SIZE)
    block_numbers = random.Random(SEED).sample(range(source.POPULATION // WIDTH), BLOCKS)
    fresh = [b * WIDTH + i for b in block_numbers for i in range(WIDTH)]
    assert not set(paired).intersection(fresh)
    return paired, fresh


def spellings(text):
    singles = set()
    pairs = set()
    for kanji, chars in groupby(text, key=source.is_kanji):
        if kanji:
            run = ''.join(chars)
            singles.update(run)
            pairs.update(run[i:i+2] for i in range(len(run)-1))
    return singles, pairs, set(katakana_runs(text))


def eligible_inputs(records, index):
    for row, data in records:
        parts = list(source_fragments(data['text']))
        keep = public_fragment_mask(parts, private_spans(data['text']))
        index.ingest((f'{row}:{parts[i].start}-{parts[i].end}', parts[i].text) for i in sorted(keep))


def evaluate_row(row, index=None, *, fluency_model=None):
    ranges = private_spans(row['text'])
    forbidden = set()
    if ranges:
        parts = list(source_fragments(row['text']))
        allowed = public_fragment_mask(parts, ranges)
        forbidden = {(p.start, p.end) for i, p in enumerate(parts) if i not in allowed}
    return evaluate_document(row['text'], is_template=index.is_template if index is not None else None,
                             withheld_spans=forbidden, fluency_model=fluency_model)


def template_effect(records, index):
    """Isolate the geographic check, including its effect on neighboring sentences."""
    counts = Counter()
    changed = []
    for row, record in records:
        pieces = list(source_fragments(record['text']))
        public = public_fragment_mask(pieces, private_spans(record['text']))
        hits = {i for i in public if index.is_template(pieces[i].text)}
        if not hits:
            continue
        counts['documents_with_matches'] += 1
        counts['matching_fragments'] += len(hits)
        _, before = evaluate_row(record)
        _, after = evaluate_row(record, index)
        lost = before['hybrid'] - after['hybrid']
        gained = after['hybrid'] - before['hybrid']
        counts['directly_removed'] += len(lost & hits)
        counts['neighbors_removed'] += len(lost - hits)
        counts['neighbors_added'] += len(gained)
        for i in sorted(lost | gained):
            change = 'direct' if i in hits else 'neighbor_removed' if i in lost else 'neighbor_added'
            changed.append((row, pieces[i].start, pieces[i].end, change))
    return {'counts': counts, 'changed_spans': changed}


def distribution(records, index):
    counts = {}
    support = {}
    for _, record in records:
        parts, masks = evaluate_row(record, index)
        types = [spellings(f.text) for f in parts]
        for name, keep in masks.items():
            if name not in counts:
                counts[name] = Counter()
                support[name] = [Counter(), Counter(), Counter()]
            a = counts[name]
            a['documents'] += bool(keep)
            a['fragments'] += len(keep)
            for i in keep:
                text = parts[i].text
                for k, pattern in MARKERS.items():
                    a[k] += bool(pattern.search(text))
                a['mixed_latin'] += bool(source.LATIN.search(text) and (types[i][0] or KANA.search(text)))
                a['question'] += bool('?' in text or '？' in text)
            for family in range(3):
                local = set()
                for i in keep: local.update(types[i][family])
                support[name][family].update(local)
    base = support['strict']
    signatures = {}
    for name, counters in support.items():
        signatures[name] = {}
        for family, before, after in zip(('kanji','pairs','katakana'),base,counters):
            frequent = {t for t,n in before.items() if n>=5}
            missing = sorted(t for t in frequent if not after[t])
            low = sorted((t for t in frequent if after[t] and 3*after[t]<=before[t]),
                         key=lambda t:(after[t]/before[t],-before[t],t))
            signatures[name][family] = {
                'baseline_supported':len(frequent), 'missing_supported':len(missing),
                'missing_examples':missing[:35],
                'source_loss_examples':[[t,before[t],after[t]] for t in low[:10]]}
    return {'counts':counts, 'spellings':signatures}


def main():
    from source_snapshot import selected_rows
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output', required=True)
    args = p.parse_args()
    paired, fresh = frames()
    groups = (paired, fresh)
    # Only the small audit frames use RAM; no article text is written to disk.
    docs = dict(selected_rows(paired + fresh))
    with TemplateIndex(':memory:', corpus_id=source.REVISION) as idx:
        eligible_inputs(docs.items(), idx)
        result = {name:distribution(((n,docs[n]) for n in rows),idx)
                  for name,rows in zip(('paired','fresh'),groups)}
        result.update(revision=source.REVISION, blocks=BLOCKS, block_width=WIDTH,
                      fresh_seed=SEED, template_index=idx.stats(),
                      template_effect={name: template_effect(((n, docs[n]) for n in ids), idx)
                                       for name, ids in zip(('paired', 'fresh'), groups)})
    from pathlib import Path
    Path(args.output).write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')


if __name__ == '__main__':
    main()
