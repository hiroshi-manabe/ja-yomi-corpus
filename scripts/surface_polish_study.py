"""Evaluate structural sentence-end guards on a fresh pinned Japanese source frame."""

import argparse
import hashlib
import json
import random
import re
import subprocess
import sys
from collections import Counter,defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import audit_final_selection as audit
import body_length
import source_qualification
import source_snapshot as source
import surface_polish as polish
from review_selection_sample import audit_frame

FRAME=20261119568
DRAW=20261119569
TECHNICAL=re.compile(r'半導体|アルゴリズム|ソフトウェア|データベース|プログラム|システム|ケーブル|電圧|回路|装置|デバイス|コマンド|サーバー|テンソル|関数')
NEAR={
    'attached_report':re.compile(r'(?:と思|って|とい[うっ]|と感じ|と述べ|などと)'),
    'internal_turn':re.compile(r'[（(](?:笑|泣|汗)[）)]|[ｗw]{2}|[~～〜]'),
    'numbered':re.compile(r'^(?:\([0-9]|（[０-９0-9]|[０-９0-9]{1,2}[.．、 　])'),
    'transaction_prompt':re.compile(r'選択|を選[んび]|入力欄|ボタン|チェック欄'),
    'heading_cluster':re.compile(r'^[^。]{1,16}[！!？?]$'),
    'duplicate_particle':re.compile(r'を.{1,10}を|だけで'),
}


def fetch():
    frame=audit_frame(FRAME,36,48)
    with ThreadPoolExecutor(max_workers=4) as pool:
        return {r:v for batch in pool.map(lambda ids:list(source.selected_rows(ids,('text','url'))),
                  [frame[i:i+48] for i in range(0,len(frame),48)]) for r,v in batch}


def prepare(records,plans,base,stage,rules,model):
    public={r:v for r,v in records.items() if source_qualification.qualifies_source(v['text'])}
    payload=[[r,public[r],sorted(plans[r][0])] for r in sorted(public)]
    checker=Path(__file__).with_name('audit_refined_eligibility.py')
    child=subprocess.run([sys.executable,'-B',str(checker),str(rules),str(base/'policy.json'),str(stage/'policy.json'),str(model)],
                         input=json.dumps(payload).encode(),stdout=subprocess.PIPE,check=True)
    passed={r:set(map(tuple,spans)) for r,spans in json.loads(child.stdout)}
    return analyze(records,public,plans,passed,stage)


def analyze(records,public,plans,passed,stage):
    context={};hits={};stages=defaultdict(Counter);control=defaultdict(list);raw=defaultdict(list)
    plus=[]; capped=[]; indirect_capped=[]; indirect_other=[]
    for row,v in sorted(public.items()):
        parts,hidden=audit.evidence(v);context[row]=parts,hidden
        flags=polish.reasons(v['text'],parts,hidden)
        marked={i for i,why in flags.items() if why & polish.SELECTED_REASONS}
        context_loss=set()
        if marked and passed[row]:
            blocked={(parts[i].start,parts[i].end) for i in hidden|marked}
            baseline,mask=body_length.evaluate_document(v['text'],withheld_spans=blocked)
            restored={(baseline[i].start,baseline[i].end) for i in mask['guarded']}
            context_loss=passed[row]-restored
        for i,p in enumerate(parts):
            if i in hidden: continue
            span=(p.start,p.end); reasons=flags.get(i,set())
            for reason in reasons: raw[reason].append((row,i))
            if span not in passed[row]: continue
            selection_stage='capped' if span in plans[row][1] else 'omitted_by_cap'
            stages[selection_stage]['eligible']+=1
            if span in context_loss:
                stages[selection_stage]['lost_with_context']+=1
                if not reasons & polish.SELECTED_REASONS:
                    stages[selection_stage]['indirect']+=1
                    (indirect_capped if selection_stage=='capped' else indirect_other).append((row,i))
            properties={'unpunctuated':not polish.TERMINATED.search(p.text),
                        'quoted':p.text.startswith(('「','『','“')),
                        'technical_proxy':bool(TECHNICAL.search(p.text))}
            for prop,applies in properties.items():
                if applies:
                    stages[selection_stage][prop]+=1
                    if reasons: stages[selection_stage]['removed_'+prop]+=1
                    if span in context_loss: stages[selection_stage]['context_lost_'+prop]+=1
            for reason in reasons: stages[selection_stage][reason]+=1
            if reasons:
                stages[selection_stage]['any']+=1
                if reasons & polish.CORE: stages[selection_stage]['core']+=1
                hits[(row,i)]=reasons
                (capped if selection_stage=='capped' else plus).append((row,i))
            else:
                for reason,similar in NEAR.items():
                    if similar.search(p.text): control[reason].append((row,i))
    def rank(x,salt):
        return hashlib.sha256(f'{DRAW}:{salt}:{x}'.encode()).digest()
    def hosts(pool,num,salt):
        out=[];rows=set()
        for r,i in sorted(pool,key=lambda x:rank(x,salt)):
            if r in rows: continue
            rows.add(r);out.append((r,i))
            if len(out)>=num: break
        return out
    pools={'capped_hits':sorted(capped,key=lambda x:rank(x,'cap')),
           'indirect_capped':sorted(indirect_capped,key=lambda x:rank(x,'indirect_cap')),
           'indirect_other':hosts(indirect_other,32,'indirect_other'),
           'additional_hits':hosts(plus,32,'extra')}
    for key,items in control.items(): pools['control_'+key]=hosts(items,5,'control_'+key)
    for key,items in raw.items(): pools['raw_'+key]=hosts([x for x in items if x not in hits],5,'raw_'+key)
    info={'revision':source.REVISION,'policy_sha256':audit.policy(stage)[1],'frame_seed':FRAME,'draw_seed':DRAW,
          'documents':len(records),'qualified_documents':len(public),'original_eligibility':{k:dict(v) for k,v in stages.items()},
          'raw_source_triggers':{k:len(v) for k,v in raw.items()},'polish_sha256':hashlib.sha256(Path(polish.__file__).read_bytes()).hexdigest()}
    return info,pools,context,hits


def peek(state,pool,first=1,last=None):
    _,pools,context,hits=state
    for n,(r,i) in enumerate(pools[pool][first-1:last],first):
        parts,hidden=context[r];p=parts[i]
        left=parts[i-1].text[-40:] if i and i-1 not in hidden else ''
        right=parts[i+1].text[:40] if i+1<len(parts) and i+1 not in hidden else ''
        print(n,sorted(hits.get((r,i),())),left,'|',p.text[:180],'|',right)


def record_reviews(state, labels):
    info,pools,context,hits=state
    result=dict(info)
    result['verdicts']={}
    for name,verdicts in labels.items():
        if len(verdicts)!=len(pools[name]):
            raise ValueError('Each reviewed center needs a verdict')
        values=[]
        for (r,i),v in zip(pools[name],verdicts):
            fragment=context[r][0][i]
            entry=audit.manifest.Entry(r,fragment.start,fragment.end,audit.manifest.text_digest(fragment.text))
            values.append({'verdict':v,'sha256':hashlib.sha256(entry.sentence_id.encode()).hexdigest()})
        result['verdicts'][name]={'count':len(values),'verdict_counts':dict(Counter(verdicts)),
                                  'receipts':[] if 'privacy' in verdicts else values}
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('base','base-rules','stage','stage-rules','model'):p.add_argument('--'+name,type=Path,required=True)
    p.add_argument('--show');p.add_argument('--review',type=Path);args=p.parse_args()
    rec=fetch(); pub={r:v for r,v in rec.items() if source_qualification.qualifies_source(v['text'])}
    result=prepare(rec,audit.base_eligible(args.base,args.base_rules,pub),args.base,args.stage,args.stage_rules,args.model)
    print(json.dumps(result[0]))
    if args.show:peek(result,args.show)
    if args.review:
        ref=json.loads(args.review.read_text())
        known={n:[w['verdict'] for w in panel['receipts']] for n,panel in ref['verdicts'].items() if panel['receipts']}
        tested=record_reviews(result,known)
        if any(tested[k]!=v for k,v in ref.items() if k!='verdicts') or any(tested['verdicts'][k]!=ref['verdicts'][k] for k in known):
            raise ValueError('Comparison population or reviewed source fingerprints changed')


if __name__=='__main__':main()
