"""Review whole short public sources from the previously measured expressive-ending trial."""
import argparse
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path
from urllib.parse import urlsplit

import assemble_selection as assemble
import expressive_ending_trial as trial
import register_audit
import selection_manifest as manifest

DOCS = Path(__file__).resolve().parents[1]/'docs'
ORIGINAL = ('genre-supplements','qualified-topic-supplements','spelling-supplements','colloquial-ending-candidates')
FORMS = (trial.FORMS[1],trial.FORMS[2])
SEED = 20261119948
MAX_SOURCE = 4500
TARGET = 12
REJECTIONS = {'privacy','boundary','interface','reading','uncertain','malformed','campaign'}


def digest(s):
    return hashlib.sha256(s.encode()).hexdigest()


def ranking(*items):
    return hashlib.sha256(manifest.canonical([SEED,*items])).hexdigest()


def collect(state):
    earlier = [json.loads((DOCS/(name+'.json')).read_bytes()) for name in ORIGINAL]
    excluded = defaultdict(set)
    taken_by_row = defaultdict(set)
    for data in earlier:
        for r in data['entries']:
            excluded[r.get('spoken_ending')].add(r['source_site_sha256'])
            taken_by_row[r['row']].add((r['start'],r['end']))
    choices = defaultdict(list)
    counts = Counter()
    def candidate(form,e,rec,q4count,kept):
        if form not in FORMS:
            return
        counts[form,'trial'] += 1
        text = rec['text']
        domain = register_audit.name_of_site(urlsplit(rec['url']).hostname)
        site = digest(domain)
        if site in excluded[form] or (e.start,e.end) in taken_by_row[e.row]:
            counts[form,'existing_site_or_span'] += 1
            return
        if len(text)>MAX_SOURCE:
            counts[form,'source_over_length'] += 1
            return
        if not any('一'<=c<='龯' for c in e.recover(text)):
            counts[form,'no_kanji'] += 1
            return
        q5n=len(kept)
        slots = len(taken_by_row[e.row] | {(s.start,s.end) for s in kept})
        rank = ranking('occurrence',form,site,e.row,e.start,e.end)
        # First prefer room even before polishing, then actual remaining room and short pages.
        choices[form,site].append(((slots>=3,q4count>=3,len(text)>2250,rank),e,text,q4count,q5n,slots))
    trial.measure(state,on_capped=candidate)
    for vals in choices.values(): vals.sort(key=lambda x:x[0])
    return choices, counts, earlier[-1]['whole_source_review_rules']


def run(state,path,stats_path):
    choices,stat,rules=collect(state)
    # Reserve one choice per site per sweep. Choose site and occurrence ranks without looking at text.
    denied_pages=set()
    accepted_site=set()
    used_rows=set()
    accepted=[]
    reviewed=defaultdict(Counter)
    byform=Counter()
    slots=defaultdict(Counter)
    forms=list(FORMS)
    plans={form: sorted(((site, vals) for (f,site),vals in choices.items() if f==form),
                         key=lambda item:(item[1][0][0][:2], ranking('site',form,item[0]))) for form in forms}
    print('candidate sites:',[len(plans[f]) for f in forms],flush=True)
    depth=0
    while any(byform[f]<TARGET and any(len(v)>depth for s,v in plans[f] if (f,s) not in accepted_site)
              for f in forms):
        for form in forms:
            for site,vals in plans[form]:
                if byform[form]>=TARGET or (form,site) in accepted_site or depth>=len(vals): continue
                _,e,text,q4count,q5n,already=vals[depth]
                if e.row in denied_pages or e.row in used_rows: continue
                print(f'\nReview {sum(sum(x.values()) for x in reviewed.values())+1} | {form} | {len(text)} chars'
                      f' | Q4 {q4count} | Q5 {q5n} | with other additions {already}\n'
                      f'CENTER {e.recover(text)}\nENTIRE SOURCE\n{text}\nEND SOURCE',flush=True)
                reply=input('reason code, or accept|English purpose|English reason > ').strip()
                if reply.startswith('accept|'):
                    _,purpose,reason=reply.split('|',2)
                    if not purpose.strip() or not reason.strip(): raise ValueError('Incomplete source review')
                    accepted.append({'row':e.row,'start':e.start,'end':e.end,'digest':e.digest.hex(),
                                     'spoken_ending':form,'whole_source_review':'accepted',
                                     'whole_source_sha256':digest(text),'source_site_sha256':site,
                                     'automatic_source_qualified':True,'reason':reason,'whole_source_purpose':purpose})
                    byform[form]+=1; accepted_site.add((form,site));used_rows.add(e.row)
                    slots[form][f'q4_{q4count}_q5_{q5n}_existing_{already}']+=1
                    reply='accepted'
                elif reply in REJECTIONS:
                    if reply=='privacy':denied_pages.add(e.row)
                else: raise ValueError('Unknown review decision')
                reviewed[form][reply]+=1
        depth+=1
    data={'revision':trial.source.REVISION,'whole_source_review_rules':rules,
          'entries':sorted(accepted,key=lambda r:(r['row'],r['start']))}
    stats={'source':trial.source.REVISION,'precision':trial.spelling.pre.PRECISION,'sampling_seed':SEED,
           'max_source_characters':MAX_SOURCE,'target_sites_per_form':TARGET,
           'trial':{f:{k:v for (category,k),v in stat.items() if f==category} for f in forms},
           'short_sources_with_new_sites':{f:len(plans[f]) for f in forms},'review':dict(reviewed),
           'before_addition':dict(slots),'evidence_sha256':trial.spelling.pre.fingerprint(data)}
    for dest,value in [(path,data),(stats_path,stats)]:
        manifest._publish(dest,manifest.canonical(value)+b'\n')
    print(json.dumps(stats,sort_keys=True),flush=True)


def verify(state,path):
    """Recheck every declared form under the original assembly contract and both pre-cap screens."""
    import audit_final_selection as audit
    import line_wrap_profile, tutoring_reuse
    from source_snapshot import selected_rows
    q5=state/'candidate-05-precision/candidates'
    settings,policy=audit.policy(q5)
    guard = json.loads((state/'candidate-04-polished/candidates/base-policy.json').read_bytes())
    cap = guard['document_cap']
    if policy!=trial.spelling.pre.PRECISION or cap['limit']!=3:
        raise ValueError('Source policy or document cap differs from the trial')
    evidence=json.loads(path.read_bytes())
    earlier=[DOCS/(n+'.json') for n in ORIGINAL]
    byrow={r['row']:r for r in evidence['entries']}
    if len(byrow)!=len(evidence['entries']): raise ValueError('Use one occurrence per source')
    bysite=defaultdict(set)
    terminal_characters=Counter()
    reserved=set()
    for cohort in ('primary','additional'):
        for groups in trial.spelling.geometry_for(cohort,q5,settings,policy).values():
            for _,rows in groups: reserved.update(rows)
    if not set(byrow)<=reserved: raise ValueError('Outside the two reserved cohorts')
    for row,rec in selected_rows(byrow,('text',)):
        r=byrow[row]
        span=manifest.Entry.from_text(row,r['start'],r['end'],rec['text'])
        if (r['digest']!=span.digest.hex()
                or set(trial.spelling.labels(span.recover(rec['text']))).intersection(FORMS)!={r['spoken_ending']}):
            raise ValueError('Source spelling differs')
        if len(rec['text']) > MAX_SOURCE:
            raise ValueError('Source exceeds the reviewed length ceiling')
        with trial.alternative_endings():
            parts, masks = trial.body_length.evaluate_document(rec['text'])
        capspans=trial.collect_selection._cap_spans(row,[(parts[i].start,parts[i].end) for i in sorted(masks['guarded'])],
                                                   cap['limit'],cap['seed'])
        if (span.start,span.end) not in capspans:
            raise ValueError('Source center is outside the alternative guarded document cap')
        spoken = trial.spelling.TERMINAL_DECORATION.sub('',span.recover(rec['text'])).rstrip()
        terminal_characters[spoken[-1]]+=1
        bysite[r['spoken_ending']].add(r['source_site_sha256'])
    if len(byrow)!=sum(map(len,bysite.values())): raise ValueError('Reused site within a form')
    original=json.loads(earlier[-1].read_bytes())
    if any(r['source_site_sha256'] in bysite.get(r['spoken_ending'],()) for r in original['entries']):
        raise ValueError('A site is already represented for this form')
    joined=assemble.load_supplements([*earlier,path])
    if len(joined['entries'])!=len(assemble.load_supplements(earlier)['entries'])+len(byrow):
        raise ValueError('Repeated an earlier approved span')
    located,_=assemble._resolve_supplements(path,q5,policy,model_directory=state/'models/rinna-gpt2-xsmall-int8',
                                            boundary_flags=line_wrap_profile.flags,
                                            locality_rules=tutoring_reuse.load_registry())
    if sum(map(len,located.values()))!=len(byrow): raise ValueError('An approved span was lost')
    for (number,group),entries in located.items():
        with manifest.ShardManifest(q5,trial.source.shards()[number],policy,readonly=True) as saved:
            _, original = audit.block(saved,group)
            if set(entries).intersection(original):
                raise ValueError('Proposed center already exists in the original precision selection')
    print(json.dumps({'assembly_verified':len(byrow),'sites_per_form':{f:len(s) for f,s in bysite.items()},
                      'total_sites':len(set.union(*bysite.values())),'last_spoken_character':dict(terminal_characters),'evidence_sha256':trial.spelling.pre.fingerprint(evidence)}))


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('state',type=Path)
    cli.add_argument('evidence',type=Path)
    sub=cli.add_mutually_exclusive_group(required=True)
    sub.add_argument('--review',type=Path,metavar='AGGREGATE_OUTPUT')
    sub.add_argument('--verify',action='store_true')
    args=cli.parse_args()
    if args.verify:verify(args.state,args.evidence)
    else:run(args.state,args.evidence,args.review)
