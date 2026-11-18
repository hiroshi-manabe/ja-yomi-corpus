"""Blindly label the writing forms of previously judged usable centers, retaining aggregate counts."""
import json
from collections import Counter
from functools import cache
from pathlib import Path

import blind_selection_review
import selection_manifest as manifest


DOCS = Path(__file__).resolve().parents[1] / 'docs'
FORMAT = 'ja-yomi-context-register-v1'
DIALECT = 'clear regional wording in the quoted Japanese, e.g. せやから、行かへんねん'
SEED = 20261119752


@cache
def load_reference():
    labels = json.loads((DOCS/'register-audit-labels.json').read_bytes())
    study = json.loads((DOCS/'register-audit.json').read_bytes())
    published = labels['codebook']
    codebook = {'forms':published['forms'], 'subjects':published['subjects'], 'additional_tag':{'r':DIALECT}}
    old = study['contextual_reviews']['v3']
    core = study['bccwj_reference']
    reference = {
        'earlier_web':{'frame_documents':study['documents'], 'panel':'v3', 'drawn':old['panel'],
                       'usable':old['quality']['+'], 'forms':old['intact_forms'], 'subjects':old['intact_subjects']},
        'bccwj':{k:core[k] for k in ('weighted_starts','context_sample_per_register','estimated_form_pct','estimated_subject_pct')},
    }
    return codebook,reference


def parse(answer):
    """A single form followed by optional subject tags; bare '?' abbreviates U."""
    if not isinstance(answer,str) or not answer:
        raise ValueError('Enter a writing form or ?.')
    if answer=='?':
        return 'U'
    book,_ = load_reference()
    form,tags = answer[0].upper(),answer[1:].lower()
    if form not in book['forms'] or form=='H':
        raise ValueError('Choose a public writing form; ? means unclear.')
    if any(t not in book['subjects'] and t!='r' for t in tags):
        raise ValueError('Unknown subject tag.')
    if len(set(tags))!=len(tags):
        raise ValueError('Use each optional tag at most once.')
    return form+''.join(sorted(tags))


def rate(state, quality, show, *, read=input, write=print, page_size=8):
    """Leave the quality verdicts fixed and reuse the identical in-memory neighborhoods."""
    _,chosen,contexts = state
    if page_size<1 or set(quality)!=set(chosen) or any(len(quality[k])!=len(v) for k,v in chosen.items()):
        raise ValueError('Expected the completed quality panel')
    codes = {k:[None]*len(v) for k,v in chosen.items()}
    order = [item for item in blind_selection_review.ordered_positions(chosen,SEED)
             if quality[item[0]][item[1]]=='usable']
    if not order:
        return codes
    if any(i in contexts[row][1] for _,_,(row,i) in order):
        raise ValueError('A withheld center cannot receive a register label')
    blind = ({},{'review':[pos for _,_,pos in order]},contexts)
    book,_ = load_reference()
    write('Writing form of each usable center. Add tags only when the wording or its neighbors support them.')
    write('Forms  '+'  '.join(f'{k}={v}' for k,v in book['forms'].items() if k!='H'))
    write('Optional tags  '+'  '.join(f'{k}={v}' for k,v in book['subjects'].items()))
    write('r='+DIALECT+'. An unmarked variety stays unknown. ? means unclear form.')
    write('Ti means informal instruction. Back revises a page, again redisplays it, quit cancels the review.')
    start = 0
    while start<len(order):
        stop = min(start+page_size,len(order))
        show(blind,'review',start,stop)
        try:
            reply = read(f'Forms for {start+1}–{stop} of {len(order)} > ').strip()
        except EOFError:
            return None
        cmd = reply.lower()
        if cmd=='quit':
            return None
        if cmd in ('again','back'):
            if cmd=='back':
                start=max(0,start-page_size)
            continue
        try:
            values=[parse(w) for w in reply.split()]
            if len(values)!=stop-start:
                raise ValueError('Enter one form per center, separated by spaces.')
        except ValueError as exc:
            write(str(exc))
            continue
        for (pool,rank,_),code in zip(order[start:stop],values,strict=True):
            codes[pool][rank]=code
        start=stop
    return codes


def summarize(quality,codes):
    if set(quality)!=set(codes):
        raise ValueError('Missing register panel')
    panels={}
    for name,verdicts in quality.items():
        forms,subjects=Counter(),Counter()
        regional=joint=0
        for verdict,answer in zip(verdicts,codes[name],strict=True):
            if verdict!='usable':
                if answer is not None:
                    raise ValueError('Only usable centers contribute register counts')
                continue
            code=parse(answer)
            forms[code[0]]+=1
            tags=set(code[1:])
            regional+=int('r' in tags)
            joint+=int({'i','t'}<=tags)
            subjects.update(tags-{'r'})
        usable=sum(forms.values())
        panels[name]={'drawn':len(verdicts),'usable':usable,'forms':dict(forms),'subjects':dict(subjects),
                      'informal_specialist':joint,'dialect':{'marked':regional,'unmarked_or_unknown':usable-regional}}
    book,reference=load_reference()
    # Copy the two published summaries before attaching them to an externally mutable report.
    return json.loads(manifest.canonical({'format':FORMAT,'codebook':book,'reference':reference,'panels':panels}))


def validate(value, quality_panels):
    book,reference=load_reference()
    if (not isinstance(value,dict) or set(value)!={'format','codebook','reference','panels'}
            or value['format']!=FORMAT or manifest.canonical(value['codebook'])!=manifest.canonical(book)
            or manifest.canonical(value['reference'])!=manifest.canonical(reference)
            or not isinstance(value['panels'],dict) or set(value['panels'])!=set(quality_panels)):
        raise ValueError('Register report or reference differs from the declared codebook')
    for name,panel in value['panels'].items():
        if not isinstance(panel,dict) or set(panel)!={'drawn','usable','forms','subjects','informal_specialist','dialect'}:
            raise ValueError('Unexpected register panel fields')
        n=quality_panels[name]['verdict_counts'].get('usable',0)
        if (type(n) is not int or not 0<=n<=quality_panels[name]['drawn']
                or type(panel['drawn']) is not int or panel['drawn']!=quality_panels[name]['drawn']
                or type(panel['usable']) is not int or panel['usable']!=n):
            raise ValueError('Register denominator differs from the quality review')
        for field,allowed in (('forms',set(book['forms'])-{'H'}),('subjects',set(book['subjects']))):
            counts=panel[field]
            if (not isinstance(counts,dict) or not counts.keys()<=allowed
                    or not all(type(v) is int and 0<v<=n for v in counts.values())):
                raise ValueError('Invalid aggregate register counts')
        dialect=panel['dialect']
        if (sum(panel['forms'].values())!=n or not isinstance(dialect,dict)
                or set(dialect)!={'marked','unmarked_or_unknown'}
                or any(type(v) is not int or not 0<=v<=n for v in dialect.values()) or sum(dialect.values())!=n):
            raise ValueError('Register totals disagree with the usable population')
        informal,specialist=(panel['subjects'].get(t,0) for t in ('i','t'))
        joint=panel['informal_specialist']
        if type(joint) is not int or not max(0,informal+specialist-n)<=joint<=min(informal,specialist):
            raise ValueError('Informal specialist count differs from its component subjects')
