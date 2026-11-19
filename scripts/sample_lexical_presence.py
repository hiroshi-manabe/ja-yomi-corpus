"""Count exact BCCWJ dictionary spellings on original pages and selected sentence surfaces."""
import argparse
from collections import Counter, defaultdict
from functools import cache
import hashlib
import json
from pathlib import Path
import shutil

from ahocorasick_rs import BytesAhoCorasick, Implementation


FORMAT = 'bccwj-ipadic-base-literal-page-support-v1'
MIN_EXCERPTS = 10


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()


def prepare(path, core, binary):
    import compare_core_vocabulary as ref
    if ref.file_sha(core) != ref.CORE_SHA:
        raise ValueError('Unexpected licensed BCCWJ core')
    directory, dictionary = ref.dictionary(binary)
    pinned = json.loads((Path(__file__).resolve().parents[1]/'docs/bccwj-word-coverage.json').read_bytes())
    if dictionary != pinned['mecab']:
        raise ValueError('The local tokenizer differs from the published comparison')
    tokenizer = ref.Tokenizer(binary, directory)
    docs = defaultdict(Counter)
    for identity, tokens, _ in ref.tokenize_corpus(ref.core_sentences(core), tokenizer):
        docs[identity].update(tokens)
    support, mass = Counter(), Counter()
    for (register, _), frequency in docs.items():
        support.update(frequency.keys())
        for token,n in frequency.items():
            mass[token] += n * (1 if register in ('PN','OW') else 2)
    if len(docs) != pinned['core']['documents'] or len(support) != pinned['core']['content_types']:
        raise ValueError('Reference reconstruction differs')
    by_spelling = defaultdict(list)
    for token, n in support.items():
        if n >= MIN_EXCERPTS:
            pos, proper, term = tokenizer.keys[token]
            by_spelling[term].append([pos, proper, n, mass[token]])
    terms = [[s, sorted(types)] for s,types in sorted(by_spelling.items())]
    data = {'format':FORMAT, 'core_sha256':ref.CORE_SHA, 'dictionary_sha256':hashlib.sha256(canonical(dictionary)).hexdigest(),
            'minimum_excerpts':MIN_EXCERPTS, 'reference_documents':len(docs), 'terms':terms}
    payload = canonical(data) + b'\n'
    from selection_manifest import _publish
    _publish(Path(path), payload)
    return hashlib.sha256(payload).hexdigest(), len(terms)


@cache
def matcher(path):
    payload = Path(path).read_bytes()
    data = json.loads(payload)
    if data['format'] != FORMAT or data['minimum_excerpts'] != MIN_EXCERPTS:
        raise ValueError('Unexpected spelling reference')
    terms = [t for t,_ in data['terms']]
    if terms != sorted(set(terms)) or any(not t for t in terms):
        raise ValueError('Noncanonical or empty reference spelling')
    machine = BytesAhoCorasick([t.encode('utf-8') for t in terms], implementation=Implementation.ContiguousNFA)
    return hashlib.sha256(payload).hexdigest(), data, machine


class Scan:
    def __init__(self, path):
        self.binding, vocab, self.machine = matcher(Path(path))
        self.pages = 0
        self.hits = [0] * len(vocab['terms'])

    def observe_raw(self, text):
        self.pages += 1
        for index in {hit[0] for hit in self.machine.find_matches_as_indexes(text.encode('utf-8'), overlapping=True)}:
            self.hits[index] += 1

    def summary(self):
        return {'reference_sha256':self.binding, 'raw_pages':self.pages, 'raw_page_support':self.hits.copy()}


def merge(raw_summaries, chosen, *, path):
    binding, vocab, machine = matcher(Path(path))
    size = len(vocab['terms'])
    raw = [0] * size
    n_pages = 0
    for summary in raw_summaries:
        ns = summary['raw_pages']
        if (summary['reference_sha256'] != binding or len(summary['raw_page_support']) != size
                or type(ns) is not int or ns < 0):
            raise ValueError('Incompatible source presence summary')
        for i,count in enumerate(summary['raw_page_support']):
            if type(count) is not int or not 0 <= count <= ns:
                raise ValueError('Invalid source page support')
            raw[i] += count
        n_pages += ns
    per_page = defaultdict(set)
    sentences = [0] * size
    n_sentences = 0
    for row,text in chosen:
        n_sentences += 1
        found = {hit[0] for hit in machine.find_matches_as_indexes(text.encode('utf-8'), overlapping=True)}
        per_page[row].update(found)
        for i in found:
            sentences[i] += 1
    pages = [0] * size
    for indices in per_page.values():
        for i in indices:
            pages[i] += 1
    if n_pages < len(per_page) or any(n > r for n,r in zip(pages,raw,strict=True)):
        raise ValueError('Selected page witnesses must be contained in the unfiltered source pages')
    return {'format':FORMAT, 'reference_sha256':binding, 'core_sha256':vocab['core_sha256'],
            'dictionary_sha256':vocab['dictionary_sha256'], 'minimum_reference_excerpts':MIN_EXCERPTS,
            'source_pages':n_pages, 'selected_pages':len(per_page), 'selected_sentences':n_sentences,
            'match':'exact unnormalized UTF-8 substring of the IPADIC base spelling; overlaps counted; document frequency',
            'type_columns':['pos','proper','reference_excerpts','twice_weighted_reference_occurrences'],
            'columns':['written_base','qualifying_reference_types','source_pages','selected_pages_in_surviving_centers','selected_sentences'],
            'terms':[[s,t,raw[i],pages[i],sentences[i]] for i,(s,t) in enumerate(vocab['terms'])]}


def counts_only(literal, vocab):
    """Encode full aggregate vectors in reference spelling order without publishing the vocabulary."""
    if (literal['format'] != FORMAT or literal['reference_sha256'] != vocab[0]
            or literal['core_sha256'] != vocab[1]['core_sha256']
            or literal['dictionary_sha256'] != vocab[1]['dictionary_sha256']
            or [[form, types] for form, types, *_ in literal['terms']] != vocab[1]['terms']):
        raise ValueError('Literal counts and the locally regenerated reference differ')
    result = {k: literal[k] for k in ('reference_sha256', 'source_pages', 'selected_pages', 'selected_sentences')}
    result['support_in_reference_order'] = [row[2:] for row in literal['terms']]
    return result


def compare(stats, vocab, gaps, sample):
    """Join exact word-identity gaps to literal evidence; all inputs are aggregate-only."""
    binding, reference, _ = vocab
    support = stats['support_in_reference_order']
    if (stats['reference_sha256'] != binding or reference['core_sha256'] != gaps['reference_sha256']
            or reference['dictionary_sha256'] != hashlib.sha256(canonical(gaps['mecab'])).hexdigest()
            or sample['text_file_sha256'] != gaps['web']['numbered_file_sha256']
            or stats['source_pages'] != sample['counts']['pages']
            or stats['selected_sentences'] != sample['written_sentences']
            or stats['selected_pages'] != sample['written_pages']):
        raise ValueError('Reference, counted source population, or selected sample differs')
    table = {}
    for (spelling, types), (raw, pages, sentences) in zip(reference['terms'], support, strict=True):
        if not (0 <= pages <= raw <= stats['source_pages'] and pages <= sentences <= stats['selected_sentences']
                and pages <= stats['selected_pages'] and bool(pages) == bool(sentences)):
            raise ValueError('Invalid raw and selected support')
        for pos, proper, excerpts, weight in types:
            table[(spelling,pos,proper)] = (excerpts, weight, raw, pages, sentences)

    def locate(record):
        key = record['lemma'], record['pos'], record['proper_noun']
        excerpts, weight, raw, pages, sentences = table[key]
        if (excerpts != record['core_excerpts'] or weight != record['core_weighted_tokens'] * 2
                or sentences != record['web_literal_exact_sentences']):
            raise ValueError('Independent reference reconstruction or selected spelling count differs')
        status = ('literal_absent_from_raw_pages' if not raw else
                  'literal_only_in_original_pages' if not sentences else 'literal_still_in_selected_centers')
        return {'spelling':key[0], 'pos':key[1], 'proper':key[2], 'core_excerpts':excerpts,
                'category':record['category'], 'status':status,
                'raw_pages':raw, 'selected_pages':pages, 'selected_sentences':sentences}

    records = gaps['web']['unobserved_keys_with_at_least_10_core_excerpts']
    gap_rows = [locate(r) for r in records]
    if any(r['web_exact_key_tokens'] != 0 for r in records) or len({(r['spelling'],r['pos'],r['proper']) for r in gap_rows}) != len(gap_rows):
        raise ValueError('Expected distinct unobserved word identities')
    strata = {}
    for n in (10, 20, 30, 50, 100):
        original = [v for v in table.values() if v[0] >= n]
        if len(original) != gaps['core']['distinct_types_by_minimum_excerpt_support'][str(n)]:
            raise ValueError('Word identity denominator differs')
        missing = [r for r in gap_rows if r['core_excerpts'] >= n]
        if len(missing) != gaps['web']['by_reference_excerpt_support'][str(n)]['unobserved']:
            raise ValueError('Missing word identity denominator differs')
        def classify(rows):
            return dict(sorted(Counter(r['status'] for r in rows).items()))
        strata[str(n)] = {'reference_types':len(original), 'missing_word_identities':len(missing),
                          'missing_breakdown':classify(missing), 'missing_by_category':{
                              c:classify(r for r in missing if r['category']==c) for c in sorted({r['category'] for r in missing})}}
    return {'format':'ja-yomi-bccwj-source-literal-gaps-v1',
            'source_sample_receipt_sha256':hashlib.sha256(canonical(sample)).hexdigest(),
            'morphology_gaps_sha256':hashlib.sha256(canonical(gaps)).hexdigest(),
            'source_groups':sample['groups'], 'source_shards':sample['shards'],
            'sample_text_sha256':sample['text_file_sha256'], 'by_reference_excerpt_support':strata,
            'missing_word_identities':gap_rows,
            'support_columns':['source_pages','selected_pages_in_surviving_centers','selected_sentences'],
            'aggregate_counts':stats}


def main():
    from selection_manifest import _publish
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest='action', required=True)
    prep = commands.add_parser('prepare', help='Create the lookup from the licensed local core and MeCab')
    prep.add_argument('--core', type=Path, required=True)
    prep.add_argument('--mecab', default=shutil.which('mecab'))
    prep.add_argument('--output', type=Path, required=True)
    make = commands.add_parser('compare', help='Compare source spelling evidence and the independent morphological gaps')
    inputs = make.add_mutually_exclusive_group(required=True)
    inputs.add_argument('--literal-counts', type=Path, help='Full aggregate returned by merge()')
    inputs.add_argument('--saved-comparison', type=Path, help='Previously published aggregate to replay offline')
    make.add_argument('--reference', type=Path, required=True, help='Lookup prepared with the prepare command')
    make.add_argument('--sample-receipt', type=Path, required=True)
    make.add_argument('--morphology-gaps', type=Path, required=True)
    make.add_argument('--output', type=Path, required=True)
    args = cli.parse_args()
    if args.action == 'prepare':
        digest, n = prepare(args.output, args.core, args.mecab)
        print(f'{n} reference spellings; SHA-256 {digest}')
        return
    vocab = matcher(args.reference)
    stats = (counts_only(json.loads(args.literal_counts.read_bytes()), vocab) if args.literal_counts
             else json.loads(args.saved_comparison.read_bytes())['aggregate_counts'])
    report = compare(stats, vocab, json.loads(args.morphology_gaps.read_bytes()), json.loads(args.sample_receipt.read_bytes()))
    _publish(args.output, canonical(report) + b'\n')


if __name__ == '__main__':
    main()
