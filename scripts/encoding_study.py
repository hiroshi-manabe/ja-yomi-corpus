"""Compare a byte-reversible encoding signal on independent Japanese reference and web documents."""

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

import encoding_quality as check
import kanji_pair_pilot
import source_snapshot as source
from passage_methods import source_fragments
from privacy_context import withheld_fragment_indices
from source_qualification import qualifies_source


SEED = 20261119607
MULTILINGUAL = re.compile("中国語|簡体字|繁体字|繁體字|台湾華語|北京語|広東語|漢文|中国文学")
GARBLED_ROW = 298016866


def reference(archive):
    counts = Counter()
    with zipfile.ZipFile(archive) as f, f.open("core_SUW.txt") as h:
        rows = (line.rstrip("\r\n").split("\t") for line in io.TextIOWrapper(h, encoding="utf-8"))
        for sample, batch in groupby(rows, key=lambda r:(r[0],r[1])):
            text = kanji_pair_pilot.reconstruct_sample(batch)
            counts['documents'] += 1
            counts['original_flagged'] += check.document_signal(text)
            # Synthesize only exact reversible fragments. Never repair the proposed corpus.
            corrupted = []
            for p in source_fragments(text):
                try:
                    data = p.text.encode('euc_jp')
                    converted = data.decode('gb18030')
                    if converted.encode('gb18030') == data:
                        corrupted.append(converted)
                except UnicodeError:
                    pass
            if len(corrupted) >= 3:
                counts['corrupt_material_with_three_roundtrippable_fragments'] += 1
                counts['artificially_corrupted_flagged'] += check.document_signal('\n'.join(corrupted))
    return dict(counts)


def gather(n_shards, *, show=False):
    catalog = source.shards()
    rng = random.Random(SEED)
    selected = sorted(rng.sample(range(len(catalog)), n_shards))
    jobs = [(catalog[n],rng.randrange(catalog[n].groups)) for n in selected]
    def scan(item):
        s, n = item
        counts = Counter()
        public_hits = []
        with source.open_shard(s, read_ahead=0) as reader:
            for row, rec in reader.rows(n, columns=('text',)):
                text = rec['text']
                flagged = check.document_signal(text)
                controls = bool(MULTILINGUAL.search(text))
                counts['documents'] += 1
                counts['multilingual_topic_cue'] += controls
                counts['flagged'] += flagged
                counts['multilingual_cue_flagged'] += flagged and controls
                if flagged:
                    parts = list(source_fragments(text))
                    if not qualifies_source(text) or withheld_fragment_indices(text,parts):
                        counts['withheld_flags'] += 1
                        continue
                    marked = [p for p in parts if check.witness(p.text)]
                    public_hits.append({'row':row,'verified_fragments':len(marked),
                                        'distinct_foreign_characters':len(set().union(*(check.witness(p.text) for p in marked)))})
                    if show:
                        for p in marked[:2]:
                            print(json.dumps([row,p.text[:100],p.text.encode('gb18030').decode('euc_jp')[:100]],ensure_ascii=False),flush=True)
        return counts,public_hits
    counts = Counter()
    hits = []
    with ThreadPoolExecutor(max_workers=4) as pool:
        for c, h in pool.map(scan,jobs):
            counts.update(c); hits.extend(h)
    return {'seed':SEED,'groups':[[s.number,n] for s,n in jobs],'counts':counts,'public_hits':hits}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--bccwj-core', type=Path, required=True)
    p.add_argument('--shards', type=int, default=36)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--show', action='store_true',help='Display only qualified flagged source and reversed readings transiently for adjudication')
    a=p.parse_args()
    r={'revision':source.REVISION,'bccwj':reference(a.bccwj_core),'held_out':gather(a.shards,show=a.show)}
    print(json.dumps({'core':r['bccwj'],'web':r['held_out']['counts']}))
    a.output.write_text(json.dumps(r,ensure_ascii=False,indent=2)+'\n')
