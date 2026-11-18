"""Draw retained and rejected fragments uniformly from the same unseen source blocks."""

import argparse
import json
import random

from compare_selection import evaluate_row, frames
from fineweb_pilot import POPULATION
from privacy_screen import private_spans, public_fragment_mask
from source_snapshot import selected_rows


def audit_frame(seed, block_count=12, width=32):
    """Reserve new complete source blocks that share no documents with the comparison."""
    if block_count < 1 or width < 1:
        raise ValueError('Block count and width must be positive')
    avoided = {row // width for frame in frames() for row in frame}
    full = POPULATION // width
    if block_count > full - len(avoided):
        raise ValueError('Not enough unused source blocks')
    draws = random.Random(seed)
    chosen = set()
    while len(chosen) < block_count:
        block = draws.randrange(full)
        if block not in avoided:
            chosen.add(block)
    return [row for block in sorted(chosen) for row in range(block * width, (block + 1) * width)]


def sample_fragments(records, method, seed, count):
    if count < 1:
        raise ValueError('Sample size must be positive')
    groups = ('retained', 'rejected')
    samples = {k: [] for k in groups}
    counts = {k: 0 for k in groups}
    rng = {k: random.Random(f'{seed}:{k}') for k in groups}
    for row, record in records:
        parts, masks = evaluate_row(record)
        eligible = public_fragment_mask(parts, private_spans(record['text']))
        for i in sorted(eligible):
            group = 'retained' if i in masks[method] else 'rejected'
            counts[group] += 1
            seen = counts[group]
            slot = seen - 1 if seen <= count else rng[group].randrange(seen)
            if slot >= count:
                continue
            part = parts[i]
            example = {'row': row, 'start': part.start, 'end': part.end,
                       'before': parts[i-1].text[-160:] if i-1 in eligible else '',
                       'text': part.text, 'after': parts[i+1].text[:160] if i+1 in eligible else ''}
            if seen <= count:
                samples[group].append(example)
            else:
                samples[group][slot] = example
    return counts, samples


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--frame-seed', type=int, default=2026111921)
    p.add_argument('--draw-seed', type=int, default=2026111922)
    p.add_argument('--count', type=int, default=24, help='Examples per side of the filter')
    p.add_argument('--method', choices=('strict','consecutive','local_ratio','sandwich','hybrid','bounded','keyword_screened'), default='hybrid')
    p.add_argument('--display-context', action='store_true', help='Display source text in this private terminal')
    args = p.parse_args()
    frame = audit_frame(args.frame_seed)
    counts, examples = sample_fragments(selected_rows(frame, columns=('text',)), args.method, args.draw_seed, args.count)
    print(json.dumps({'frame_seed':args.frame_seed, 'draw_seed':args.draw_seed, 'method':args.method,
                      'documents':len(frame), 'population':counts}, ensure_ascii=False), flush=True)
    for name, draw in examples.items():
        for n, item in enumerate(draw, 1):
            entry = item if args.display_context else {k:item[k] for k in ('row','start','end')}
            print(json.dumps({'group': name, 'number': n, **entry}, ensure_ascii=False))


if __name__ == '__main__':
    main()
