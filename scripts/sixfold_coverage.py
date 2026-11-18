"""Count the spelling 六倍 in the existing lexical-search frame. Emit only aggregates."""

import argparse
import io
import json
import random
import re
import zipfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from itertools import groupby
from pathlib import Path

import collect_selection
import kanji_pair_pilot
import passage_methods
import privacy_context
import source_qualification
import source_snapshot as source
import spelling_rescue


NUMERALS = '0-9０-９〇零一二三四五六七八九十百千万億兆'
EXPRESSION = re.compile(rf'([{NUMERALS}]+(?:[・.．〜～、,，-][{NUMERALS}]+)*)倍')


def expression_kind(prefix):
    if prefix == '六':
        return 'exact_six'
    if any(c in prefix for c in '・.．'):
        return 'decimal'
    if any(c in prefix for c in '〜～、,，-'):
        return 'range_or_enumeration'
    return 'larger_number'


def reference_counts(path):
    counts = Counter()
    documents = 0
    with zipfile.ZipFile(path) as archive, archive.open('core_SUW.txt') as f:
        rows = (line.rstrip('\r\n').split('\t') for line in io.TextIOWrapper(f, encoding='utf-8'))
        for _, items in groupby(rows, key=lambda row: (row[0], row[1])):
            documents += 1
            text = kanji_pair_pilot.reconstruct_sample(items)
            for m in EXPRESSION.finditer(text):
                if m[1].endswith('六'):
                    counts[expression_kind(m[1])] += 1
    return {'bccwj_documents': documents, 'occurrences': dict(counts)}


def _frame(shard):
    first, = collect_selection.frame_groups(shard, collect_selection.SEED, 1_000_000)
    rng = random.Random(f'forms:{source.REVISION}:{spelling_rescue.SEED}:{shard.number}')
    second = rng.randrange(shard.groups - 1)
    return first, second + (second >= first)


def _scan(shard, digit_probe, *, digits_only=False):
    import pyarrow.compute as pc
    counts = Counter()
    first, second = _frame(shard)
    with source.open_shard(shard, read_ahead=0) as reader:
        for number in (first,) if digits_only else (first, second):
            probe = digit_probe and number == first
            regex = '[6６六]倍' if probe else '六倍'
            for _, record in reader.rows(number, columns=('text',), text_mask=lambda a: pc.match_substring_regex(a, regex)):
                counts['documents'] += 1
                counts['digit_probe_documents'] += int(probe)
                if not record:
                    continue
                text = record['text']
                if probe:
                    for form in {m[1] for m in EXPRESSION.finditer(text)} & {'6', '６', '六'}:
                        counts['digit_probe/' + form] += 1
                if digits_only or '六倍' not in text:
                    continue
                counts['raw'] += 1
                if not source_qualification.qualifies_source(text):
                    continue
                parts = list(passage_methods.source_fragments(text))
                if privacy_context.withheld_fragment_indices(text, parts):
                    continue
                counts['initial_clear'] += 1
                counts['over_8000' if len(text) > 8000 else 'at_most_8000'] += 1
                for p in parts:
                    if '六倍' in p.text:
                        counts['matching_fragments'] += 1
                        for hit in EXPRESSION.finditer(p.text):
                            if hit[1].endswith('六'):
                                kind = expression_kind(hit[1])
                                if kind == 'exact_six' and p.text[hit.end():].startswith('速'):
                                    kind = 'six_speed_compound'
                                counts['cleared/' + kind] += 1
    return counts


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--core', type=Path, help='Licensed local core_SUW.zip, used only for aggregate counts')
    p.add_argument('--replay-web', action='store_true', help='Re-read the existing 350 groups and count numeric forms')
    p.add_argument('--digits-only', action='store_true', help='Read just the 11 baseline numeric-spelling probe groups')
    args = p.parse_args()
    if not args.core and not args.replay_web and not args.digits_only:
        p.error('Supply --core, --replay-web or --digits-only')
    if args.replay_web and args.digits_only:
        p.error('--replay-web already includes --digits-only')
    output = {}
    if args.core:
        output['reference'] = reference_counts(args.core)
    if args.replay_web or args.digits_only:
        from functools import partial
        shards = source.shards()[::17] if args.digits_only else source.shards()
        counts = Counter()
        with ThreadPoolExecutor(6) as pool:
            for group in pool.map(partial(_scan, digits_only=args.digits_only), shards, (s.number % 17 == 0 for s in shards)):
                counts.update(group)
        output['web'] = dict(counts)
    print(json.dumps(output, ensure_ascii=False, sort_keys=True))


if __name__ == '__main__':
    main()
