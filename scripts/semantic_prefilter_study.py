"""Measure traffic reaching the embedding model after a reproducible short-anchor shortlist."""

import argparse
import json
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from review_selection_sample import audit_frame
from semantic_prefilter import SeedPrefilter
from semantic_spam_study import Encoder, load_sources, matched_three, panels, windows
from source_snapshot import REVISION, selected_rows

FRAME = 20261119531


def study(directory, known_scores, *, show=False):
    groups = panels()
    random_rows = audit_frame(FRAME,12,32)
    parts = [random_rows[i:i+32] for i in range(0,len(random_rows),32)]
    with ThreadPoolExecutor(4) as pool:
        future = pool.submit(load_sources,sum(groups.values(),[]))
        random_sources = {r:v['text'] for result in pool.map(lambda ids:list(selected_rows(ids,('text',))),parts) for r,v in result}
        labeled_sources = future.result()
    seed_windows = {r:[w[2] for w in windows(labeled_sources[r])] for r in groups['seeds']}
    records = {**labeled_sources,**random_sources}
    comparisons = {k:v for k,v in groups.items() if k!='seeds'}
    comparisons['random_source'] = sorted(random_sources)
    scored = json.loads(known_scores.read_text())['scores']
    stats, elapsed = {}, {}
    for width in (5,6,7):
        search = SeedPrefilter(seed_windows,width)
        start = time.perf_counter()
        evidence = {r:search.evidence(v) for r,v in records.items()}
        elapsed[width] = round(time.perf_counter()-start,3)
        for required in (2,3,4):
            tag = f'width{width}_passages{required}'
            stats[tag] = {k:{'documents':len(rows),'shortlisted':
                sum(max(evidence[r].values(),default=0)>=required for r in rows)} for k,rows in comparisons.items()}
            stats[tag]['surviving_verified_pairs'] = [r for r in (52180453,167492779)
                if evidence[r].get(scored[str(r)]['raw_nearest'],0)>=required]
            if width == 6 and required == 3:
                trial = {r:[seed for seed,count in evidence[r].items() if count>=required]
                         for r in sorted(random_sources) if max(evidence[r].values(),default=0)>=required}
                known_high = [r for r,ref in scored.items() if ref['raw_six']>=.9]
                paired = {r:evidence[int(r)].get(scored[r]['raw_nearest'],0) for r in known_high}
    # Encode exactly the source/seed pairs surviving the predefined 6-character, 3-witness rule.
    encoder = Encoder(directory)
    candidates = {r:windows(random_sources[r]) for r in trial}
    surfaces = list(dict.fromkeys([s for batch in seed_windows.values() for s in batch] +
                                  [w[2] for batch in candidates.values() for w in batch]))
    start = time.perf_counter()
    embeddings = dict(zip(surfaces,encoder.encode(surfaces)))
    runtime = time.perf_counter()-start
    vectors = {r:np.array([embeddings[s] for s in batch]) for r,batch in seed_windows.items()}
    bins = {str(t):0 for t in (.86,.88,.9)}
    for row, refs in trial.items():
        v = np.array([embeddings[w[2]] for w in candidates[row]])
        score = max(matched_three(v,vectors[seed]) for seed in refs)
        for t in bins:
            bins[t] += score >= float(t)
        if show and score >= .88:
            # Only fragments returned by the current privacy screen reach this transient display.
            sample = candidates[row]
            print('source',row,score, [sample[i][2][:100] for i in sorted({0,len(sample)//2,len(sample)-1})])
    return {'revision':REVISION,'random_frame_seed':FRAME,'random_rows':len(random_rows),
            'random_characters':sum(map(len,random_sources.values())), 'grid':stats,
            'fixed_width6_passages3':{'known_pair_evidence':paired,'random_ruri_at_or_above':bins,
            'shortlisted_random_documents':len(trial),'distinct_encoded_windows_including_seeds':len(surfaces)}},elapsed,runtime


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--model-dir',type=Path,required=True)
    p.add_argument('--scores',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--show',action='store_true')
    args=p.parse_args()
    report,timing,model_time=study(args.model_dir,args.scores,show=args.show)
    args.output.write_text(json.dumps(report,indent=2)+'\n')
    print('lexical scans by width in seconds',timing,'model in seconds',round(model_time,3))


if __name__=='__main__':
    main()
