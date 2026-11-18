"""Verify rare spellings on predefined independent blocks of the pinned Japanese source.

Usage: python scripts/audit_spelling_coverage.py --include-secondary --fluency-model PATH --output FILE
The model can be recreated with scripts/fluency.py and the licensed BCCWJ core.
Only aggregates and previously reviewed, privacy-screened witnesses are emitted.
"""

import argparse
import hashlib
import json
import random
import re
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path
from urllib.parse import urlsplit

import compare_selection
import fineweb_pilot as source
from fluency import ShapeModel
from kana_balance import katakana_runs
from privacy_screen import private_spans, public_fragment_mask
from source_snapshot import selected_rows
from template_index import TemplateIndex, may_contain_place


BANNER = 'ランキング上位商品↑'
TERMS = ('レイプ', '県名', '位商')
# Spellings observed in this audit. Keep unmatched contexts explicit.
PREFECTURE_BOUNDARY = re.compile(r'県名(?:古屋市|張市|西郡|物)')
WITNESSES = {
    '55645287:2264-2312': ('レイプ', 'Public film commentary identifying the song used in a fictional scene in A Clockwork Orange.'),
    '372979321:146-214': ('レイプ', 'Public film review describing the themes and directorial choices of Revenge.'),
    '376867091:452-477': ('県名', 'Spreadsheet instructions for filling a range of cells with prefecture names.'),
    '70214003:1220-1277': ('県名', 'The writer reflects on listing the names of several prefectures in speculation about earthquakes.'),
}


def frame_offsets(seed, width, omit, *, include_tail):
    blocks = source.POPULATION // width
    if include_tail and source.POPULATION % width:
        blocks += 1
    chosen = random.Random(seed).sample(range(blocks), 24)
    offsets = [row for block in chosen for row in range(block * width, min((block + 1) * width, source.POPULATION))]
    return [row for row in offsets if row not in omit], {
        'seed': seed, 'width': width, 'ordered_blocks': chosen,
        'partial_final_block_in_sampling_frame': include_tail, 'excluded_overlapping_rows': sum(n in omit for n in offsets),
    }


def measures(hits):
    return {'spans': len(hits), 'documents': len({n for n, _ in hits}), 'hosts': len({h for _, h in hits})}


def audit(offsets, terms, model, *, outside_banner_only=False):
    docs = []
    seen = set()
    with TemplateIndex(':memory:', corpus_id=source.REVISION) as index:
        for number, record in selected_rows(offsets, columns=('text', 'url')):
            text = record['text']
            if number in seen:
                raise ValueError('Source reader returned a duplicate')
            seen.add(number)
            if may_contain_place(text):
                compare_selection.eligible_inputs([(number, record)], index)
            possible_pair = any(term in text for term in terms if term != 'レイプ')
            if outside_banner_only:
                possible_pair = '位商' in text.replace(BANNER, '')
            if possible_pair or ('レイプ' in terms and 'レイプ' in unicodedata.normalize('NFKC', text)):
                docs.append((number, record))
        if seen != set(offsets):
            raise ValueError('Source reader did not return the specified frame')

        return summarize(seen, docs, index, terms, model, outside_banner_only=outside_banner_only)


def summarize(seen, docs, index, terms, model, *, outside_banner_only=False):
    ranks = Counter(literal_occurrences=0, occurrences_inside_shopping_banner=0)
    hits = defaultdict(lambda: defaultdict(list))
    verified = []
    candidate_documents = 0
    contexts = defaultdict(Counter)
    for number, record in docs:
        candidate_documents += 1
        parts, masks = compare_selection.evaluate_row(record, index, fluency_model=model)
        public = public_fragment_mask(parts, private_spans(record['text']))
        for i in sorted(public):
            part = parts[i]
            surface = part.text
            for term in terms:
                if term == 'レイプ':
                    present = term in katakana_runs(surface)
                else:
                    present = term in (surface.replace(BANNER, '') if outside_banner_only else surface)
                if not present:
                    continue
                host = urlsplit(record['url']).hostname
                if not host:
                    raise ValueError('Missing source host')
                methods = [method for method, indexes in masks.items() if i in indexes]
                for method in ['public_fragments', *methods]:
                    hits[term][method].append((number, host))
                coord = f'{number}:{part.start}-{part.end}'
                if term == '県名':
                    for match in re.finditer(term, surface):
                        if PREFECTURE_BOUNDARY.match(surface, match.start()):
                            kind = 'boundary_before_municipality_or_specialty'
                        elif coord in WITNESSES and WITNESSES[coord][0] == term:
                            kind = 'reviewed_prefecture_names'
                        else:
                            kind = 'unclassified'
                        for method in ['public_fragments', *methods]:
                            contexts[method][kind] += 1
                if term == '位商':
                    ranks['literal_occurrences'] += surface.count(term)
                    ranks['occurrences_inside_shopping_banner'] += surface.count(BANNER)
                if coord in WITNESSES:
                    expected_term, note = WITNESSES[coord]
                    if term == expected_term:
                        verified.append({'term': term, 'coordinate': coord, 'host': host, 'note': note,
                                         'sha256_utf8': hashlib.sha256(surface.encode()).hexdigest(), 'methods': methods})
    expected = {key for key in WITNESSES if int(key.split(':')[0]) in seen}
    if expected != {w['coordinate'] for w in verified}:
        raise ValueError('A reviewed witness was absent or withheld')
    stages = ['public_fragments', 'strict', 'consecutive', 'local_ratio', 'sandwich', 'hybrid', 'bounded', 'fluency']
    return {'documents': len(seen), 'template_index': index.stats(),
            **({'documents_with_pair_outside_banner_before_screening': candidate_documents} if outside_banner_only else {}),
            'counts': {term: {method: measures(hits[term][method]) for method in stages} for term in terms},
            **({'prefecture_name_pair_occurrences_by_context': dict(contexts)} if '県名' in terms else {}),
            'ranking_hits_in_public_spans': dict(ranks),
            'reviewed_host_lower_bounds': {t: len({v['host'] for v in verified if v['term'] == t}) for t in terms},
            'reviewed_witnesses': sorted(verified, key=lambda w: (w['term'], int(w['coordinate'].split(':')[0]), w['coordinate']))}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--fluency-model', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--include-secondary', action='store_true', help='Search additional blocks for 位商 outside the shopping banner')
    args = parser.parse_args()
    model = ShapeModel.load(args.fluency_model)
    omitted = set().union(*compare_selection.frames())
    primary, params = frame_offsets(20261120, 500, omitted, include_tail=True)
    report = {'revision': source.REVISION, 'population': source.POPULATION,
              'model_sha256': hashlib.sha256(args.fluency_model.read_bytes()).hexdigest(),
              'coordinates': 'Zero-based global document row and half-open Unicode code-point offsets in the original text.',
              'methods': 'Spans, documents and source hostnames counted independently for each method. Candidate totals include all matching privacy-screened fragments, even where manual review would reject them. The assistant reviewed the listed witnesses in context. Every document participates in the geographic index for its frame.',
              'primary': {**params, **audit(primary, TERMS, model)}}
    if args.include_secondary:
        secondary, params = frame_offsets(20261119202, 3000, omitted.union(primary), include_tail=False)
        report['secondary_outside_shopping_banner'] = {
            **params, **audit(secondary, ('位商',), model, outside_banner_only=True)}
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
