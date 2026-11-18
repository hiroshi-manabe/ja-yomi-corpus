"""Two independent blind reviews of a pinned line-transition rule on reserved production rows."""
import argparse
import hashlib
import json
import random
import re
import socket
from contextlib import ExitStack, redirect_stdout
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import audit_final_selection as audit
import blind_selection_review as blind
import line_wrap_candidate as rule
import line_wrap_study as discovery
import line_wrap_validation_frame as frame
import precision_policy
import precision_preflight as pre
import selection_manifest as manifest
import source_snapshot as source
from projected_parquet import ProjectedShardReader

RULE = 'fdc6786e97a887a3a2dfc8d954bf093ef5ef6090bb54951fc1fddbc0e5d54179'
DRAW = 20261119883
ORDER = (20261119884, 20261119885)
CAPS = {'rule_positive':36,'heading_or_label':6,'independent_turn':6,'other_unpunctuated':6,'paragraph':6}
HEADING = re.compile(r'^[【\[◆■●◇□○▽▼※・▶0-9０-９]|(?:とは|には|では|について|まとめ|ご紹介|第[一二三四五六七八九十\d]+章|一覧|の方法|の特徴|の理由)$')
LABELS = discovery.RELATIONS


def stratum(a,b,gap):
    if rule.flags(a,gap,b):
        return 'rule_positive'
    kind=discovery.transition(a,gap)
    if kind=='same_line':
        return None
    if kind=='closed_turn' or (kind!='terminal' and b.startswith(('「','『'))):
        return 'independent_turn'
    if kind in ('terminal','blank_line'):
        return 'paragraph'
    if HEADING.search(a) or (len(a)<=24 and not re.search(r'[ぁ-ん]{2}',a)):
        return 'heading_or_label'
    return 'other_unpunctuated'


def prepare(directory):
    settings,policy=audit.policy(directory)
    if (policy!=pre.PRECISION or settings['rules_sha256']!=precision_policy.rule_hashes()
            or hashlib.sha256(Path(rule.__file__).read_bytes()).hexdigest()!=RULE):
        raise ValueError('Validation requires the frozen rule and original precision policy')
    config=json.loads(frame.PLAN.read_bytes())
    if pre.fingerprint(sorted(frame.reserved_rows()))!=config['frame_sha256']:
        raise ValueError('Reserved row frame changed')
    q5=precision_policy.PrecisionPolicy(None)
    catalog=source.shards()
    def read_shard(number):
        shard=catalog[number]
        counts=Counter()
        pools=defaultdict(list)
        contexts={}
        if not (directory/'provenance'/f'{number:03d}.json').is_file():
            raise ValueError('Unfinished precision shard')
        with (ProjectedShardReader(shard) as reader,
              manifest.ShardManifest(directory,shard,policy,readonly=True) as saved):
            for n,group in frame.geometry():
                if n!=number:
                    continue
                if group.number==audit.frame_group(shard,settings,final=True)[0]:
                    raise ValueError('This group is reserved for final quality review')
                actual,entries=audit.block(saved,group.number)
                if reader.groups[group.number]!=actual or group!=actual:
                    raise ValueError('Pinned source bounds changed')
                rows=frame.sampled_rows(number,group)
                by_row=defaultdict(list)
                for entry in entries:
                    if entry.row in rows:
                        by_row[entry.row].append(entry)
                seen=set()
                for row,record in reader.rows(group.number,columns=('text',)):
                    if row not in rows:
                        continue
                    seen.add(row)
                    selections=by_row.pop(row,[])
                    counts['assessed_rows']+=1
                    counts['saved_occurrences']+=len(selections)
                    if not selections:
                        continue
                    text=record['text']
                    if not audit.allowed_source(text,settings) or q5.privacy_hold(text):
                        counts['whole_source_withheld_occurrences']+=len(selections)
                        continue
                    parts,hidden=audit.evidence(record)
                    positions={(p.start,p.end):i for i,p in enumerate(parts)}
                    gaps=['']+[text[left.end:right.start] for left,right in zip(parts,parts[1:])]
                    for entry in selections:
                        entry.recover(text)
                        i=positions[entry.start,entry.end]
                        if i in hidden or i-1 in hidden or i==0:
                            counts['no_visible_predecessor']+=1
                            continue
                        counts['visible_pairs']+=1
                        name=stratum(parts[i-1].text,parts[i].text,gaps[i])
                        if name:
                            pools[name].append((row,i))
                            contexts[row]=parts,hidden,gaps
                if seen!=rows or by_row:
                    raise ValueError('Missing source row or occurrence')
        return counts,pools,contexts
    counts=Counter(); by_name=defaultdict(list); contexts={}
    with ThreadPoolExecutor(max_workers=2) as workers:
        for count,pool,context in workers.map(read_shard,range(frame.SHARDS)):
            counts.update(count);contexts.update(context)
            for k,v in pool.items(): by_name[k].extend(v)
    if counts['assessed_rows']!=config['documents']:
        raise ValueError('Not all reserved documents were assessed')
    used=set(); selected={}; available={}
    for j,(name,cap) in enumerate(CAPS.items()):
        eligible=sorted(by_name[name]); grouped=defaultdict(list)
        for row,i in eligible:
            grouped[row].append(i)
        available[name]={'occurrences':len(eligible),'documents':len(grouped)}
        rng=random.Random(DRAW+j)
        docs=sorted(set(grouped)-used)
        draw=rng.sample(docs,min(cap,len(docs)));used.update(draw)
        selected[name]=[(row,rng.choice(grouped[row])) for row in draw]
    return {'frame_sha256':config['frame_sha256'],'rule_sha256':RULE,'policy':policy,
            'draw_seed':DRAW,'blind_order_seeds':ORDER,'counts':dict(counts),'population':available},selected,contexts


def show(state,key,start,stop):
    _,chosen,context=state
    for rank,(row,i) in enumerate(chosen[key][start:stop],start+1):
        parts,hidden,gaps=context[row]
        def passage(begin,end):
            out=[]
            for k in range(begin,end):
                if k>begin:
                    out.append(' ↵ ' if '\n' in gaps[k] or '\r' in gaps[k] else ' ')
                out.append('[withheld]' if k in hidden else parts[k].text)
            return ''.join(out)
        left=passage(max(0,i-2),i)[-165:]
        right=passage(i+1,min(i+3,len(parts)))[:150]
        center='[withheld]' if i in hidden else parts[i].text
        count=len(re.findall(r'\r\n|[\r\n]',gaps[i]))
        spacing='blank separation' if count>=2 else 'line break'
        print(rank,json.dumps([left,spacing,center,right],ensure_ascii=False))


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('directory',type=Path)
    cli.add_argument('--output',required=True,type=Path)
    cli.add_argument('--first-review-socket',type=Path,help='Private local Unix socket for the first reviewer')
    args=cli.parse_args()
    with ExitStack() as stack:
        listener=None
        if args.first_review_socket:
            path=args.first_review_socket
            if path.exists() or path.parent.stat().st_mode & 0o077:
                raise ValueError('Use a new socket in a private directory')
            listener=stack.enter_context(socket.socket(socket.AF_UNIX,socket.SOCK_STREAM))
            listener.bind(str(path))
            path.chmod(0o600)
            stack.callback(path.unlink,missing_ok=True)
            listener.listen(1)
        state=prepare(args.directory)
        judgments=[]
        for number,seed in enumerate(ORDER,1):
            with ExitStack() as channel:
                read=input
                if number==1 and listener:
                    conn,_=listener.accept()
                    channel.enter_context(conn)
                    receive=channel.enter_context(conn.makefile('r',encoding='utf-8'))
                    send=channel.enter_context(conn.makefile('w',encoding='utf-8',buffering=1))
                    channel.enter_context(redirect_stdout(send))
                    def read(prompt=''):
                        print(prompt,flush=True)
                        line=receive.readline()
                        if not line:
                            raise EOFError
                        return line.rstrip('\r\n')
                print(f'Reviewer {number}, type start when ready. All items mix controls and matches. '
              'Judge whether the center must be joined to the previous fragment. '
              'Use h for an independent center after a heading or label, d for an independent turn, '
              'r for an independent sentence, x for a different defect, ? for uncertainty, and p for privacy.',flush=True)
                if read().strip()!='start':
                    return
                values=blind.rate(state,show,seed=seed,codes=LABELS,read=read)
                if values is None: return
                judgments.append(values)
                print('This review is recorded. The next reviewer uses a separate order.',flush=True)
    output=dict(state[0],panels={})
    for name,positions in state[1].items():
        a,b=[r[name] for r in judgments]
        output['panels'][name]={'documents':len(positions),'first':dict(Counter(a)),'second':dict(Counter(b)),
            'agree_dependent':sum(x==y=='dependent_continuation' for x,y in zip(a,b,strict=True)),
            'agree_independent':sum(x in ('independent_turn','independent_paragraph_or_sentence','new_sentence_after_heading_or_label')
                                    and y in ('independent_turn','independent_paragraph_or_sentence','new_sentence_after_heading_or_label')
                                    for x,y in zip(a,b,strict=True)),
            'different_dependency_verdict':sum((x=='dependent_continuation')!=(y=='dependent_continuation') for x,y in zip(a,b,strict=True))}
    args.output.write_text(json.dumps(output,indent=2,sort_keys=True)+'\n')
    print('Both reviews recorded. Only aggregate judgments are in the report.',flush=True)


if __name__=='__main__':
    main()
