"""Replay a uniform sample of actual retained spans from a complete candidate frame."""

import argparse
import bisect
import hashlib
import json
import random
import zlib
from pathlib import Path

import selection_manifest as manifest
import source_snapshot as source
from passage_methods import source_fragments
from privacy_screen import private_spans, public_fragment_mask


def draw(directory, count, seed):
    state = manifest.candidate_status(directory)
    if state['complete_shards'] != len(source.shards()):
        raise ValueError('This draw needs decisions for every shard in the declared frame')
    total = state['sentences']
    if not 0 < count <= total:
        raise ValueError('Sample size must be positive and no larger than the retained population')
    ranks = sorted(random.Random(seed).sample(range(total), count))
    seen = 0
    selected = []
    for shard in source.shards():
        with manifest.ShardManifest(directory, shard, state['policy_sha256'], readonly=True) as m:
            groups = m.db.execute('SELECT group_id,first_row,rows,selections FROM groups WHERE selections>0 ORDER BY group_id')
            for n, first, rows, kept in groups:
                left = bisect.bisect_left(ranks, seen)
                right = bisect.bisect_left(ranks, seen + kept, lo=left)
                if left < right:
                    group = source.Group(n, first, rows)
                    blob, digest = m.db.execute('SELECT spans,digest FROM groups WHERE group_id=?', (n,)).fetchone()
                    payload = zlib.decompress(blob)
                    if hashlib.sha256(payload).digest() != digest:
                        raise ValueError('Candidate span block checksum differs')
                    entries = list(manifest._ordered(group, manifest._decode(group, payload)))
                    if len(entries) != kept:
                        raise ValueError('Candidate span block count differs')
                    selected.extend(entries[r - seen] for r in ranks[left:right])
                seen += kept
    if seen != total or len(selected) != count:
        raise ValueError('Candidate population changed during sampling')
    return state, selected


def contexts(entries):
    by_row = {}
    for e in entries:
        by_row.setdefault(e.row, []).append(e)
    for row, record in source.selected_rows(by_row, columns=('text',)):
        text = record['text']
        parts = list(source_fragments(text))
        safe = public_fragment_mask(parts, private_spans(text))
        indices = {(p.start,p.end):i for i,p in enumerate(parts)}
        for entry in by_row.pop(row):
            surface = entry.recover(text)
            i = indices[(entry.start,entry.end)]
            if i not in safe:
                yield {'state':'withheld_on_replay'}
                continue
            yield {'id':entry.sentence_id, 'before':parts[i-1].text[-160:] if i-1 in safe else '',
                   'text':surface, 'after':parts[i+1].text[:160] if i+1 in safe else ''}
    if by_row:
        raise ValueError('Upstream source omitted one or more sampled rows')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('directory', type=Path)
    p.add_argument('--count', type=int, default=32)
    p.add_argument('--seed', type=int, default=2026111931)
    p.add_argument('--display-context', action='store_true')
    args = p.parse_args()
    state, selected = draw(args.directory, args.count, args.seed)
    print(json.dumps({'policy':state['policy_sha256'], 'total':state['sentences'], 'seed':args.seed, 'count':args.count}), flush=True)
    for i, example in enumerate(contexts(selected), 1):
        if not args.display_context:
            example = {k:v for k,v in example.items() if k in ('id','state')}
        print(json.dumps({'number':i, **example}, ensure_ascii=False), flush=True)


if __name__ == '__main__':
    main()
