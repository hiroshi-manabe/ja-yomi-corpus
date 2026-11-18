"""Replay a pinned precision policy on a memory-only input stream."""

import json
import sys
from pathlib import Path


def replay(policy, records, manifest):
    for row,record,spans in records:
        if policy.privacy_hold(record['text']):
            yield row,True,[]
            continue
        entries=[manifest.Entry.from_text(row,a,b,record['text']) for a,b in spans]
        survivors=policy.choose(record,entries) if entries else []
        if not set(survivors)<=set(entries):
            raise ValueError('Precision replay added spans to its base')
        yield row,False,[(e.start,e.end) for e in survivors]


def main():
    rules=Path(sys.argv[1])
    sys.path.insert(0,str(rules.resolve()))
    import precision_policy
    import selection_manifest as manifest
    expected=json.loads(Path(sys.argv[2]).read_bytes())
    model=Path(sys.argv[3]) if len(sys.argv)>3 else None
    policy=precision_policy.load(expected,model)
    print(json.dumps(list(replay(policy,json.load(sys.stdin),manifest))))


if __name__=='__main__':
    main()
