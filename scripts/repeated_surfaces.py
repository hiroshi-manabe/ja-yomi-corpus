"""Measure exact repetition in a completed selection using its existing span digests."""

import argparse
import hashlib
import json
import random
from collections import Counter
from itertools import groupby
from pathlib import Path

import selection_manifest as manifest
import source_snapshot as source


def band(n):
    if n == 1:
        return '1'
    if n < 5:
        return '2-4'
    if n < 20:
        return '5-19'
    return '20+'


def selected_blocks(directory, state):
    for shard in source.shards():
        with manifest.ShardManifest(directory, shard, state['policy_sha256'], readonly=True) as m:
            for _, entries, _ in m.blocks():
                if entries:
                    yield entries


def profile(directory, draw_seed=2026111946, per_band=8):
    """Sample equally among occurrences in each repetition band. Keep no article text."""
    state = manifest.candidate_status(directory)
    if state['complete_shards'] != len(source.shards()):
        raise ValueError('The selection frame must be complete before profiling repetition')
    counts = Counter()
    for entries in selected_blocks(directory, state):
        counts.update(e.digest for e in entries)
    histogram = Counter(counts.values())
    total = sum(n * forms for n, forms in histogram.items())
    if total != state['sentences']:
        raise ValueError('Selected count differs from verified blocks')
    occurrences, types = Counter(), Counter()
    for n, forms in histogram.items():
        occurrences[band(n)] += n * forms
        types[band(n)] += forms
    ranks = {label: set(random.Random(f'{draw_seed}:{label}').sample(range(pop), min(pop, per_band)))
             for label, pop in occurrences.items()}
    seen = Counter()
    panel = []
    doc_counts = Counter()
    for entries in selected_blocks(directory, state):
        for _, group in groupby(entries, key=lambda e: e.row):
            repeated = set()
            for entry in group:
                n = counts[entry.digest]
                if n > 1:
                    repeated.add(entry.digest)
                label = band(n)
                if seen[label] in ranks[label]:
                    panel.append((entry, label, n))
                seen[label] += 1
            doc_counts.update(repeated)
    bands = {label: {'occurrences': occurrences[label], 'distinct_surfaces': types[label]}
             for label in ('1', '2-4', '5-19', '20+')}
    limits = {k: sum(max(0, n - k) * forms for n, forms in histogram.items()) for k in (1, 3, 8)}
    signature = hashlib.sha256()
    for digest in sorted(counts):
        signature.update(digest)
    summary = {'surface_set_sha256':signature.hexdigest(), 'policy_sha256': state['policy_sha256'], 'assessed_rows': state['assessed_rows'],
               'revision': source.REVISION, 'seed': draw_seed, 'per_band': per_band,
               'occurrences': total, 'distinct_surfaces': len(counts), 'bands': bands,
               'repeated_in_multiple_documents': sum(v > 1 for v in doc_counts.values()),
               'repeated_in_one_document_only': sum(v == 1 for v in doc_counts.values()),
               'omitted_at_each_cap': limits, 'max_occurrences': max(histogram, default=0)}
    return summary, [(entry, label, n, doc_counts[entry.digest] if n > 1 else 1) for entry, label, n in panel]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--display-context', action='store_true')
    args = parser.parse_args()
    summary, panel = profile(args.directory)
    print(json.dumps(summary, indent=2), flush=True)
    if args.output:
        args.output.write_text(json.dumps(summary, indent=2) + '\n')
    if args.display_context:
        from review_manifest_sample import contexts
        for ordinal, ((_, label, n, docs), example) in enumerate(zip(panel, contexts([e for e, *_ in panel]), strict=True), 1):
            print(json.dumps({'number': ordinal, 'band':label, 'occurrences':n, 'documents':docs,
                              'before':example.get('before','')[-80:], 'text':example.get('text','')[:220],
                              'after':example.get('after','')[:80], 'state':example.get('state','displayed')},
                             ensure_ascii=False), flush=True)


if __name__ == '__main__':
    main()
