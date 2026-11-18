"""Compare projected/sparse reads on four disjoint pinned candidate-frame groups."""

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import struct
import time

from collect_selection import frame_groups
from projected_parquet import ProjectedShardReader
from source_snapshot import REVISION, ShardReader, shards


GROUPS = {47:((4,False),(8,True)),139:((6,True),(15,False))}


def measure(reader, number, projected, responses):
    before = responses.copy()
    start_bytes = reader.source.bytes_received
    tick = time.monotonic()
    rows = reader.rows if projected else lambda g,columns: ShardReader.rows(reader,g,columns)
    digest = hashlib.sha256()
    n = 0
    for row, record in rows(number,columns=('text','url')):
        digest.update(struct.pack('>Q',row))
        for field in ('text','url'):
            payload = record[field].encode()
            digest.update(struct.pack('>Q',len(payload)))
            digest.update(payload)
        n += 1
    delta = responses-before
    return {'seconds':round(time.monotonic()-tick,4),'rows':n,'sha256':digest.hexdigest(),
            'bytes':reader.source.bytes_received-start_bytes, 'http_statuses':dict(delta)}


def run(repeated):
    catalog = shards()
    groups, footers = [], []
    for number, choices in GROUPS.items():
        shard = catalog[number]
        responses = Counter()
        reader = ProjectedShardReader(shard)
        reader.source.session.hooks['response'].append(
            lambda response,*a,**kw:responses.update([response.status_code]))
        tick = time.monotonic()
        with reader:
            footers.append({'shard':number, 'bytes':reader.source.bytes_received,
                            'seconds':round(time.monotonic()-tick,4),'http_statuses':dict(responses)})
            selected = frame_groups(shard,2026111917,64)
            for pos,projected_first in choices:
                group = selected[pos]
                schedule = [projected_first, not projected_first]
                if repeated:
                    schedule += list(reversed(schedule))
                metrics = {'sparse':[], 'projected':[]}
                for use in schedule:
                    metrics['projected' if use else 'sparse'].append(measure(reader,group,use,responses))
                values = [m for side in metrics.values() for m in side]
                if len({(m['rows'],m['sha256']) for m in values}) != 1:
                    raise RuntimeError('Ordered row counts or data differ')
                groups.append({'shard':number, 'group':group,'projected_first':projected_first, **metrics})
    return {'revision':REVISION,'footers':footers,'groups':groups}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--balanced-repeat', action='store_true', help='Run ABBA or BAAB per group')
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    result = json.dumps(run(args.balanced_repeat),indent=2)+'\n'
    if args.output:
        args.output.write_text(result)
    else:
        print(result,end='')
