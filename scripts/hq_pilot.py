"""Compare passage recovery on a pinned FineWeb2-HQ Japanese sample without storing its text."""

import argparse
import hashlib
import json
import random
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace

import source_snapshot


DATASET = 'epfml/FineWeb2-HQ'
REVISION = 'c0c06e94fd3a44ae9e802b2b0fc533817601eb5e'
FRAME_SEED = 2026111951
DRAW_SEED = 2026111952


def external_files():
    import requests
    entries = []
    url = f'{source_snapshot.HUB}/api/datasets/{DATASET}/tree/{REVISION}/jpn_Jpan?limit=1000'
    with requests.Session() as client:
        while url:
            with client.get(url, timeout=45) as response:
                response.raise_for_status()
                entries.extend({'path': x['path'], 'sha256': x['lfs']['oid'], 'size': x['size']}
                               for x in response.json() if x['type']=='file' and x['path'].endswith('.parquet'))
                url = response.links.get('next', {}).get('url')
    ordered = sorted(entries, key=lambda x:x['path'])
    if len(ordered)!=565 or len({x['path'] for x in ordered})!=len(ordered):
        raise ValueError('Unexpected HQ Japanese source files')
    return ordered


@contextmanager
def read_file(spec):
    import pyarrow as pa
    import pyarrow.parquet as pq
    with source_snapshot.VirtualParquet(SimpleNamespace(**spec),0) as file:
        file.url=f'{source_snapshot.HUB}/datasets/{DATASET}/resolve/{REVISION}/{spec["path"]}'
        size=spec['size']
        footer=file.fetch(size-8,size)
        n=int.from_bytes(footer[:4],'little')
        if footer[4:]!=b'PAR1' or not 0<n<size-8:
            raise ValueError('Invalid HQ Parquet footer')
        meta=pq.read_metadata(pa.BufferReader(file.fetch(size-n-8,size)))
        yield pq.ParquetFile(file,metadata=meta,pre_buffer=False)


def _sample_file(spec):
    rng=random.Random(f'{FRAME_SEED}:{spec["path"]}')
    with read_file(spec) as table:
        number=rng.randrange(table.num_row_groups)
        group=table.read_row_group(number,columns=['id','text','url']).to_pylist()
        return [(spec['path'],number,i,group[i]) for i in sorted(rng.sample(range(len(group)),min(24,len(group))))]


def main():
    import body_recovery
    from privacy_context import withheld_fragment_indices
    from urllib.parse import urlsplit
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--display-context',action='store_true')
    parser.add_argument('--output',type=Path)
    args=parser.parse_args()
    files=random.Random(FRAME_SEED).sample(external_files(),16)
    panel=[]
    populations=Counter(); hosts=set(); docs=0
    drawrng=random.Random(DRAW_SEED)
    with ThreadPoolExecutor(max_workers=4) as pool:
        for records in pool.map(_sample_file,files):
            for path,g,n,rec in records:
                docs+=1
                data=rec['text']
                parts,masks=body_recovery.evaluate_document(data)
                hidden=withheld_fragment_indices(data,parts)
                if masks['final'] & hidden:
                    raise ValueError('Hidden text reached the audit pool')
                ranks=random.Random(f'{DRAW_SEED}:{rec["id"]}').sample(sorted(masks['final']),min(3,len(masks['final'])))
                if ranks:
                    hosts.add(urlsplit(rec['url']).hostname)
                    populations['documents']+=1
                populations['eligible_before_cap']+=len(masks['final'])
                for j in ranks:
                    populations['eligible_after_cap']+=1
                    observed=populations['eligible_after_cap'];slot=observed-1 if observed<=64 else drawrng.randrange(observed)
                    if slot>=64:continue
                    item={'before':parts[j-1].text[-90:] if j>0 and j-1 not in hidden else '',
                          'text':parts[j].text[:240], 'after':parts[j+1].text[:90] if j+1<len(parts) and j+1 not in hidden else ''}
                    if observed<=64:panel.append(item)
                    else:panel[slot]=item
    res={'revision':REVISION,'documents':docs,'selected':populations,'hosts':len(hosts),'selected_files':[x['path'] for x in files],
         'frame_seed':FRAME_SEED,'draw_seed':DRAW_SEED,'panel_count':len(panel),
         'policy_sha256':hashlib.sha256(Path(body_recovery.__file__).read_bytes()).hexdigest()}
    print(json.dumps(res),flush=True)
    if args.output:args.output.write_text(json.dumps(res,indent=2)+'\n')
    if args.display_context:
        for i,e in enumerate(panel,1): print(i,json.dumps(e,ensure_ascii=False),flush=True)


if __name__=='__main__':
    main()
