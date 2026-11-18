"""Inspect physical line transitions only in the completed preflight and earlier unsealed panels."""
import argparse
import json
import random
import re
from collections import Counter, defaultdict
from pathlib import Path

import audit_final_selection as audit
import blind_selection_review as blind
import body_length
import body_recovery
import precision_policy
import line_wrap_candidate as candidate
import precision_preflight as pre
import source_snapshot as source
import surface_polish
from projected_parquet import ProjectedShardReader

SEED = 20261119871
END = re.compile(r'[。｡．.!?！？…‥]+[」』”’）)］\]]*$')
TURN = re.compile(r'[」』”]$|[（(](?:笑|泣|汗)[)）]$|[wｗ]{1,4}$')
CONCESSIVE = re.compile(r'(?:て|で)も$')
PARTICLE = re.compile(r'[,，、]$|(?:から|まで|なら|れば|ながら|について|として|よって|ために|ので|を|が|は|に|へ|と|で)$')
CAPS = {'concessive': 28, 'case_or_connective': 28, 'other_unpunctuated': 24,
        'closed_turn': 8, 'blank_line': 8, 'terminal': 8}


RELATIONS = {'b':'dependent_continuation','h':'new_sentence_after_heading_or_label',
             'd':'independent_turn','r':'independent_paragraph_or_sentence',
             'x':'broken_or_other_reason','?':'uncertain','p':'privacy'}


def transition(left, gap):
    lines = body_recovery.base.LINE_END.findall(gap)
    if not lines or not gap.isspace():
        return 'same_line'
    if len(lines) > 1:
        return 'blank_line'
    left = left.rstrip()
    if END.search(left):
        return 'terminal'
    if TURN.search(left):
        return 'closed_turn'
    if CONCESSIVE.search(left):
        return 'concessive'
    if PARTICLE.search(left) or body_recovery.BAD_PREVIOUS.search(left):
        return 'case_or_connective'
    return 'other_unpunctuated'


def frames(shard, config, reader, bounded):
    used = set()
    for n in pre.selected_groups(shard, config):
        rows = pre.document_frame(shard.number, reader.groups[n])
        used.update(rows)
        yield 'six_shard_preflight', n, rows
    for prospective in (False, True):
        n,rng = audit.frame_group(shard, config, prospective=prospective)
        group = reader.groups[n]
        domain = range(group.first_row, group.first_row+group.rows)
        if prospective:
            excluded = bounded | audit.register_overlap(shard, group)
            domain = [row for row in domain if row not in excluded]
        rows = set(rng.sample(domain, min(len(domain),audit.PROSPECTIVE_PER_SHARD if prospective else audit.PER_SHARD)))
        if n == audit.frame_group(shard,config,final=True)[0] or rows & used:
            raise ValueError('Previously reviewed panels must be separate from each other and final rejection')
        used.update(rows)
        yield 'older_pilots', n, rows


def study(directory, indexed=None):
    config, child = audit.policy(directory)
    if child != pre.PRECISION or config['rules_sha256'] != precision_policy.rule_hashes():
        raise ValueError('Precision policy or fragment rules changed')
    privacy = precision_policy.PrecisionPolicy(None)
    bounded = audit.bounded_tuning_rows()
    contexts, text_for_draw, classifications = {}, {}, {}
    target = defaultdict(list)
    populations = defaultdict(Counter)
    all_retained = []
    frozen_counts = Counter()
    for sh in source.shards()[:pre.SHARDS]:
        with ProjectedShardReader(sh) as reader, audit.manifest.ShardManifest(directory,sh,child,readonly=True) as saved:
            for frame,n,rows in frames(sh,config,reader,bounded):
                group, entries = audit.block(saved,n)
                if group != reader.groups[n]:
                    raise ValueError('Pinned group differs from production')
                wanted = defaultdict(list)
                for entry in entries:
                    if entry.row in rows:
                        wanted[entry.row].append(entry)
                seen=set()
                for row,record in reader.rows(n,columns=('text',)):
                    if row not in rows:
                        continue
                    seen.add(row)
                    es = wanted.pop(row,[])
                    if not es:
                        continue
                    text = record['text']
                    if not audit.allowed_source(text,config) or privacy.privacy_hold(text):
                        raise ValueError('Privacy gate currently withholds a selected page')
                    parts,hidden = audit.evidence(record)
                    contexts[row] = parts,hidden
                    positions = {(p.start,p.end):i for i,p in enumerate(parts)}
                    membership=set()
                    for e in es:
                        e.recover(text)
                        i=positions[e.start,e.end]
                        membership.add(i)
                        kind='start_or_withheld'
                        if i in hidden:
                            raise ValueError('Privacy gate currently withholds a selected center')
                        if i>0 and i-1 not in hidden:
                            a,b=parts[i-1:i+1]
                            kind=transition(a.text,text[a.end:b.start])
                        key=(row,i)
                        classifications[key]=kind
                        populations[frame][kind]+=1
                        if frame=='six_shard_preflight':
                            all_retained.append(key)
                            if indexed is not None:
                                text_for_draw[row]=text
                        if kind in CAPS:
                            target[kind].append(key)
                    affected={j for j in range(1,len(parts)) if j not in hidden and j-1 not in hidden
                              and candidate.flags(parts[j-1].text,text[parts[j-1].end:parts[j].start],parts[j].text)}
                    if affected:
                        direct=affected & membership
                        frozen_counts['direct']+=len(direct)
                        protected=set(hidden)|{k for k,v in surface_polish.reasons(text,parts,hidden).items()
                                               if v & surface_polish.SELECTED_REASONS}
                        blocked={(parts[j].start,parts[j].end) for j in protected|affected}
                        _, adjusted=body_length.evaluate_document(text,withheld_spans=blocked)
                        frozen_counts['extra_lost_if_used_as_barrier']+=len((membership-direct)-adjusted['guarded'])
                        if direct:
                            frozen_counts['affected_pages']+=1
                            for j in direct:
                                frozen_counts['direct_'+classifications[row,j]]+=1
                if seen!=rows or wanted:
                    raise ValueError('Source did not supply prior frame')
                populations[frame]['source_documents']+=len(rows)
    original=audit.random_draw(sorted(all_retained),36,pre.DRAW_SEED)
    previous=json.loads((Path(__file__).resolve().parents[1]/'docs/precision-production-preflight.json').read_bytes())
    if pre.fingerprint(original)!=previous['panels']['retained']['whole_draw_sha256']:
        raise ValueError('Original reviewed retained panel differs')
    diagnostic={}
    position=None
    if indexed is not None:
        order=blind.ordered_positions({'precision_omitted':[None]*24,'retained':original},pre.BLIND_SEED)
        pool,_,position=order[indexed-1]
        if pool!='retained':
            raise ValueError('Private review reference must be in the retained panel')
        row,i=position
        parts,hidden=contexts[row]
        text=text_for_draw[row]
        spans={(parts[j].start,parts[j].end) for j in hidden}
        computed,grades=body_length.evaluate_document(text,withheld_spans=spans)
        assert computed==parts
        diagnostic={'transition':classifications[position],
                    'guarded_routes':[k for k in ('core','recovery_dialogue','recovery_technical','recovery_informal') if i in grades[k]],
                    'flagged_by_trailing_edge_rule':parts[i-1].text.endswith(('」','』')) or bool(body_length.TRAILING.search(parts[i-1].text)),
                    'flagged_by_existing_recovery_lookbehind':bool(body_recovery.BAD_PREVIOUS.search(parts[i-1].text)),
                    'flagged_by_polish':bool(surface_polish.reasons(text,parts,hidden).get(i,set())&surface_polish.SELECTED_REASONS)}
    panels = {k:audit.random_draw(sorted(target[k]),CAPS[k],SEED+j) for j,k in enumerate(CAPS)}
    if position is not None:
        diagnostic['included_in_transition_review']=any(position in draw for draw in panels.values())
    return {'source':source.REVISION,'policy':child,'draw_seed':SEED,'frame_counts':populations,
            'diagnostic':diagnostic,'candidate_counts':dict(frozen_counts)},panels,contexts


def main():
    arg=argparse.ArgumentParser(description=__doc__)
    arg.add_argument('directory',type=Path)
    arg.add_argument('--review',type=Path)
    arg.add_argument('--private-case',action='store_true',help='Read the previously known mixed-panel rank in memory')
    options=arg.parse_args()
    index=int(input('Private prior rank > ')) if options.private_case else None
    state=study(options.directory,index)
    if options.review:
        verdicts=blind.rate(state,audit.show,seed=SEED+100,codes=RELATIONS)
        if verdicts is None:
            return
        value=dict(state[0],panels={})
        for name,positions in state[1].items():
            values=verdicts[name]
            if len(values)!=len(positions) or not set(values)<=set(RELATIONS.values()):
                raise ValueError('Incomplete transition assessment')
            value['panels'][name]={'reviewed':len(positions),'distinct_documents':len({row for row,_ in positions}),
                                   'judgments':dict(Counter(values))}
        # The first review identifies a known development case. Its rank and
        # individual coordinate must never be recorded in the evidence.
        options.review.write_text(json.dumps(value,indent=2,sort_keys=True)+'\n')
    else:
        print(json.dumps(state[0],sort_keys=True))


if __name__=='__main__':
    main()
