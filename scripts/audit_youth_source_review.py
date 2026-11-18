"""Validate a youth correspondence privacy diagnostic with bounded, aggregate-only data."""

from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import argparse
import hashlib
import json
from pathlib import Path
import random

from audit_source_qualification import Source, private_review
import body_selection
import fineweb_pilot
import privacy_context
import source_qualification
from source_snapshot import selected_rows
import youth_source_review as youth


SEEDS = (20261119591, 20261119592)
BLOCKS = 24
WIDTH = 384


def collect(fetch=None):
    if fetch is None:
        fetch = lambda rows: selected_rows(rows, columns=('text',))

    def frame(seed):
        blocks = random.Random(seed).sample(range(fineweb_pilot.POPULATION // WIDTH), BLOCKS)
        rows = [r for b in blocks for r in range(b*WIDTH, (b+1)*WIDTH)]
        counts = Counter()
        subjects = {}
        for doc, record in fetch(rows):
            text = record['text']
            counts['source'] += 1
            if not youth.SCHOOL.search(text) or not youth.RELATION.search(text):
                continue
            flags = youth.components(text)
            parts, masks = body_selection.evaluate_document(text)
            if not masks['body']:
                continue
            counts['school_relationship_with_body'] += 1
            eligible = masks['body']
            covered = privacy_context.withheld_fragment_indices(text, parts)
            if covered:
                denied = {(parts[i].start,parts[i].end) for i in covered}
                eligible &= body_selection.evaluate_document(text, withheld_spans=denied)[1]['body']
            qualifies = bool(eligible) and source_qualification.qualifies_source(text)
            trigger = youth.needs_youth_privacy_review(text)
            counts['eligible_with_both_topics'] += qualifies
            counts['diagnostic_all'] += trigger
            counts['diagnostic_eligible'] += bool(trigger and qualifies)
            if trigger:
                pool = 'diagnostic_eligible' if qualifies else 'diagnostic_already_omitted'
            elif not qualifies:
                continue
            elif flags['fiction']:
                pool = 'fiction_or_mixed_controls'
            elif flags['personal'] and flags['correspondence']:
                pool = 'near_miss_eligible'
            else:
                pool = 'other_school_relationship_controls'
            # Center the review on a relationship-bearing fragment even if the
            # original body or privacy masks only kept other nearby writing.
            ranked = sorted(range(len(parts)), key=lambda i: (
                bool(youth.RELATION.search(parts[i].text)),
                bool(youth.SCHOOL.search(' '.join(p.text for p in parts[max(0,i-1):i+2]))),
                bool(youth.PERSONAL.search(parts[i].text)),
                i in eligible, -i), reverse=True)
            subjects[doc] = (Source(parts, [ranked[0]], [], qualifies, ()), pool)
        if counts['source'] != len(rows):
            raise RuntimeError('Incomplete frame')
        return counts, subjects

    with ThreadPoolExecutor(max_workers=len(SEEDS)) as executor:
        groups = list(executor.map(frame, SEEDS))
    totals = sum((g[0] for g in groups), Counter())
    subjects = {k:v for _, group in groups for k, v in group.items()}
    by_pool = defaultdict(list)
    for d, (pg, group) in subjects.items():
        by_pool[group].append(d)
    rng = random.Random(20261119594)
    blind = []
    for group, ids in sorted(by_pool.items()):
        n = 24 if group.startswith('diagnostic') else 12
        blind.extend((group,d,subjects[d][0].eligible[0]) for d in rng.sample(sorted(ids), min(n,len(ids))))
    rng.shuffle(blind)
    return totals, {d:p for d,(p,g) in subjects.items()}, blind


def report(totals, blind, labels):
    verd = defaultdict(Counter)
    if labels:
        if len(labels) != len(blind) or set(labels) - set('GFDLU'):
            raise ValueError('Invalid blind verdicts')
        for label,(group,_,_) in zip(labels,blind):
            verd[group][label] += 1
    return {'seeds': list(SEEDS), 'source_revision': fineweb_pilot.REVISION,
            'sampler': {'blocks_per_seed':BLOCKS,'block_width':WIDTH,'blind_seed':20261119594},
            'policy_sha256':hashlib.sha256(Path(youth.__file__).read_bytes()).hexdigest(),
            'counts':totals,'sample':Counter(g for g,_,_ in blind), 'blind_verdicts':verd}


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--review',action='store_true')
    cli.add_argument('--report',type=Path)
    args=cli.parse_args()
    totals,pages,samples=collect()
    labels=private_review(pages,samples,signals=(youth.PROFILE,youth.CORRESPONDENCE)) if args.review else None
    doc=json.dumps(report(totals,samples,labels),ensure_ascii=False,indent=2)+'\n'
    if args.report:args.report.write_text(doc)
    else:print(doc,end='')
