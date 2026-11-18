"""Check one pinned whole-source selection policy over an in-memory pipe."""

import json
import sys
from pathlib import Path


def main(rules,base_policy,stage_policy,model):
    sys.path.insert(0,str(rules.resolve()))
    import refine_selection
    import selection_manifest as manifest
    expected=json.loads(stage_policy.read_bytes())
    base=json.loads(base_policy.read_bytes())
    use_model=model if 'semantic_campaigns' in expected else None
    qualify='source_qualification_sha256' in expected
    options={'qualify':qualify,'model_directory':use_model}
    if 'final_checks' in expected:
        options['final_checks']=True
    derived=refine_selection.recipe(base,**options)
    if derived!=expected:
        raise ValueError('Pinned refinement, runtime or model differs from the actual candidate policy')
    print('[',end='')
    for j,(row,record,coordinates) in enumerate(json.load(sys.stdin)):
        entries=[manifest.Entry.from_text(row,a,b,record['text']) for a,b in coordinates]
        kept=refine_selection.choose(record,entries,**options) if entries else []
        if j: print(',',end='')
        print(json.dumps([row,[(e.start,e.end) for e in kept]]),end='')
    print(']')


if __name__=='__main__':
    main(*(Path(s) for s in sys.argv[1:]))
