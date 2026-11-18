"""Isolated source-policy replay over an in-memory pipe; outputs only span offsets."""

import hashlib
import inspect
import json
import sys
from pathlib import Path


def main(rules, policy):
    sys.path.insert(0,str(rules.resolve()))
    import body_length
    import collect_selection
    config=json.loads(policy.read_bytes())
    if config['method']!='guarded' or config['templates']!='none':
        raise ValueError('Original eligibility replay expects a guarded base')
    for name,expected in config['rule_files_sha256'].items():
        if hashlib.sha256((rules/name).read_bytes()).hexdigest()!=expected:
            raise ValueError(f'Archived base dependency differs: {name}')
    cap=config['document_cap']
    if hashlib.sha256(inspect.getsource(collect_selection._cap_spans).encode()).hexdigest()!=cap['implementation_sha256']:
        raise ValueError('Original document cap differs')
    print('[',end='')
    for n,(row,text) in enumerate(json.load(sys.stdin)):
        parts,masks=body_length.evaluate_document(text)
        allowed=[(parts[i].start,parts[i].end) for i in sorted(masks['guarded'])]
        kept=collect_selection._cap_spans(row,allowed,cap['limit'],cap['seed'])
        if n: print(',',end='')
        print(json.dumps([row,allowed,kept]),end='')
    print(']')


if __name__=='__main__':
    main(Path(sys.argv[1]),Path(sys.argv[2]))
