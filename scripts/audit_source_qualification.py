"""Bounded source-diverse qualification audit. Persist aggregates only."""

import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import random
import re
import sys
import unicodedata

import body_selection
import fineweb_pilot
import privacy_context as context
from privacy_screen import private_spans, public_fragment_mask
import source_qualification as qualification
from source_snapshot import selected_rows


DEVELOPMENT = (20261119545, 20261119546, 20261119547)
INDEPENDENT = (20261119575, 20261119576, 20261119577)
LABELS = frozenset('GFDLU')


@dataclass
class Source:
    parts: list
    eligible: list
    targeted: list
    qualified: bool
    topics: tuple


def prepare(seeds, fetch=None):
    """Draw sixteen 32-document source blocks per seed, as in the previous audit."""
    if fetch is None:
        fetch = lambda rows: selected_rows(rows, columns=('text',))

    def frame(seed):
        block_count = (fineweb_pilot.POPULATION + 31) // 32
        blocks = random.Random(seed).sample(range(block_count), 16)
        rows = [r for b in blocks for r in range(b * 32, min(b * 32 + 32, fineweb_pilot.POPULATION))]
        pages = {}
        seen = set()
        for doc, record in fetch(rows):
            seen.add(doc)
            text = record['text']
            parts, baseline = body_selection.evaluate_document(text)
            eligible = baseline['body']
            if not eligible:
                continue
            before = set(range(len(parts))) - public_fragment_mask(parts, private_spans(text))
            hidden = context.withheld_fragment_indices(text, parts)
            if hidden - before:
                denied = {(parts[i].start, parts[i].end) for i in hidden}
                eligible &= body_selection.evaluate_document(text, withheld_spans=denied)[1]['body']
            if not eligible:
                continue
            targeted = []
            for i in sorted(eligible):
                local = ' '.join(p.text for p in parts[max(0, i-1):i+2])
                risk = (context.SENSITIVE, context.ILLNESS, context.TREATMENT, context.FORENSIC,
                        context.FERTILITY_PROCEDURE, context.TESTIMONIAL)
                identifiers = (context.SELF, context.RELATIVE, context.QUESTIONER,
                               context.TIMELINE, context.PATIENT_VOICE)
                if any(rx.search(local) for rx in risk) and (
                        any(rx.search(local) for rx in identifiers) or context._named(local)):
                    targeted.append(i)
            markers = {'health': qualification.HEALTH, 'intimate': qualification.INTIMATE,
                       'legal_finance': qualification.LEGAL_FINANCE, 'educational': qualification.NEUTRAL,
                       'creative_work': qualification.WORK, 'public_science': qualification.PUBLIC_WORK}
            topics = tuple(key for key, rx in markers.items() if rx.search(text))
            pages[doc] = Source(parts, sorted(eligible), targeted, qualification.qualifies_source(text), topics)
        if seen != set(rows):
            raise RuntimeError('Incomplete source frame')
        return pages

    with ThreadPoolExecutor(max_workers=len(seeds)) as executor:
        groups = list(executor.map(frame, seeds))
    result = {doc: page for group in groups for doc, page in group.items()}
    if sum(map(len, groups)) != len(result):
        raise RuntimeError('Source sets overlap')
    return result


def sample(pages, stage):
    rng = random.Random(20261119549 if stage == 'development' else 20261119581)
    if stage == 'development':
        pool = sorted(doc for doc, pg in pages.items() if pg.targeted)
        special = rng.sample(pool, min(32, len(pool)))
        other = rng.sample(sorted(set(pages) - set(special)), 24)
        samples = [('source_targeted', doc, rng.choice(pages[doc].targeted)) for doc in special]
        samples.extend(('source_uniform_remaining', doc, rng.choice(pages[doc].eligible)) for doc in other)
        random.Random(20261119535).shuffle(samples)
        return samples
    keep = sorted(d for d, pg in pages.items() if pg.qualified)
    uniform = rng.sample(keep, min(48, len(keep)))
    # Draw uniform first. A separate sample enriches for retained sensitive
    # subjects, excluding all sources already in that simple random sample.
    topic = [d for d in sorted(set(keep)-set(uniform)) if
             set(pages[d].topics) & {'health','intimate','legal_finance'}]
    stress = rng.sample(topic, min(16, len(topic)))
    rejected = sorted(set(pages)-set(keep))
    withheld = rng.sample(rejected, min(16, len(rejected)))
    samples = [(pool, d, rng.choice(pages[d].eligible)) for pool, docs in
               [('qualified_uniform', uniform), ('qualified_sensitive_topic', stress),
                ('withheld_uniform', withheld)] for d in docs]
    random.Random(20261119583).shuffle(samples)
    return samples


def summarize(pages, stage, samples, labels=None):
    counts = defaultdict(Counter)
    for page in pages.values():
        for group in ('all', *page.topics):
            counts[group].update(sources_before=1, spans_before=len(page.eligible),
                                 sources_qualified=int(page.qualified), spans_qualified=len(page.eligible)*page.qualified)
    reviews = defaultdict(lambda: defaultdict(Counter))
    if labels is not None:
        if len(samples) != len(labels) or set(labels)-LABELS:
            raise ValueError('Expected one verdict G, F, D, L or U per blinded source')
        for (side, doc, _index), label in zip(samples, labels):
            reviews[side]['qualified' if pages[doc].qualified else 'withheld'][label] += 1
    return {'stage': stage, 'source_revision': fineweb_pilot.REVISION,
            'seeds': list(DEVELOPMENT if stage=='development' else INDEPENDENT),
            'block_length': 32, 'blocks_per_seed': 16,
            'source_gate_sha256': hashlib.sha256(Path(qualification.__file__).read_bytes()).hexdigest(),
            'upstream_privacy_sha256': hashlib.sha256(Path(context.__file__).read_bytes()).hexdigest(),
            'upstream_mask': 'body', 'coverage_proxies': dict(counts),
            'draw_sizes': dict(Counter(g for g, _, _ in samples)), 'verdicts': reviews}


def private_review(pages, samples, signals=None):
    """A transient, locally pseudonymized read. Write only aggregate verdicts."""
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        raise SystemExit('Context review requires an interactive private terminal')
    from sudachipy import dictionary
    tokenizer = dictionary.Dictionary().create()

    def mask(piece):
        piece = unicodedata.normalize('NFKC', piece)
        piece = re.sub(r'https?://[^\s　)）]+|[\w.+-]+@[\w.-]+|@[\w-]+', '〔識別子〕', piece)
        piece = re.sub(r'[一-龯々ァ-ヺー]{2,10}(?=小学校|中学校|高等学校|大学附属|総合病院|株式会社)', '〔施設名〕', piece)
        piece = re.sub(r'(\d{1,3})歳', lambda m: '〔未成年〕' if int(m[1]) < 18 else '〔成人〕', piece)
        piece = re.sub(r'[0-9]+(?:[-./:][0-9]+)*', '〔数〕', piece)
        words = list(tokenizer.tokenize(piece))
        rendered = []
        for ix, word in enumerate(words):
            kind, subtype, detail = word.part_of_speech()[:3]
            s = word.surface()
            if subtype == '固有名詞':
                s = '〔' + (detail if detail in ('人名','地名') else '固有名') + '〕'
            elif subtype == '数詞':
                s = '〔数〕'
            elif re.search('[A-Za-z]{2}', s) or (word.is_oov() and kind in ('名詞','補助記号') and len(s)>1):
                s = '〔語〕'
            elif (ix+1 < len(words) and words[ix+1].surface() in
                  ('さん','さま','様','ちゃん','君','くん','氏','被告','容疑者') and kind in ('名詞','代名詞')
                  and s not in ('皆','みな','患者','お客','読者','母','父','お母','お父','子ども')):
                s = '〔呼称〕'
            rendered.append(s)
        return re.sub(r'(〔[^〕]+〕)(?:\1)+', r'\1', ''.join(rendered))

    if signals is None:
        signals = (context.SENSITIVE, context.ILLNESS, context.TREATMENT, context.PROFILE)

    def display(p, i, wide):
        hits = [j for j, o in enumerate(p) if any(rx.search(o.text) for rx in signals)]
        anchor = min(hits, key=lambda j: abs(i-j), default=0)
        radius = 3 if wide else 1
        ids = [*range(max(0,i-radius), min(len(p),i+radius+1)), 0, anchor]
        if wide:
            ids.extend([*range(max(0,anchor-2), min(len(p),anchor+3)), len(p)//2, len(p)-1])
        for j in dict.fromkeys(ids):
            n = (105 if wide else 70) if j == i else (84 if wide else 39)
            s = p[j].text
            print(('> ' if j == i else '  ') + mask(s if len(s) <= n else s[:n-10] + '…' + s[-9:]))

    result = []
    for rank, (_, doc, i) in enumerate(samples, 1):
        print(f'Blind source {rank}/{len(samples)}')
        parts = pages[doc].parts
        display(parts, i, False)
        while True:
            reply = input('G/F/D/L/U or M for more context > ').strip().upper()
            if reply == 'M':
                display(parts, i, True)
            elif reply in LABELS:
                result.append(reply)
                break
    return result


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('stage', choices=['development','independent'])
    cli.add_argument('--review', action='store_true', help='Read pseudonymized contexts in a private terminal (SudachiPy required)')
    cli.add_argument('--report', type=Path, help='Write aggregate-only JSON')
    args = cli.parse_args()
    dataset = prepare(DEVELOPMENT if args.stage=='development' else INDEPENDENT)
    draws = sample(dataset, args.stage)
    labels = private_review(dataset, draws) if args.review else None
    report = json.dumps(summarize(dataset, args.stage, draws, labels), ensure_ascii=False, indent=2) + '\n'
    if args.report:
        args.report.write_text(report, encoding='utf-8')
    else:
        print(report, end='')
