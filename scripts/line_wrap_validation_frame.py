"""Reserve a document frame before opening any text for independent line-wrap validation."""
import argparse
import bisect
import json
import random
from functools import cache
from pathlib import Path

import audit_final_selection as audit
import precision_preflight as pre
import selection_manifest as manifest
import source_snapshot as source

GROUP_SEED, ROW_SEED = 20261119881, 20261119882
SHARDS, GROUPS, ROWS = 9, 3, 256
PLAN = Path(__file__).resolve().parents[1]/'docs/line-wrap-validation-frame.json'


def sampled_rows(shard, group):
    generator=random.Random(f'wrap-rows:{source.REVISION}:{ROW_SEED}:{shard}:{group.number}')
    return set(generator.sample(range(group.first_row,group.first_row+group.rows), ROWS))


@cache
def geometry():
    data=json.loads(PLAN.read_bytes())
    if (data['revision']!=source.REVISION or data['row_seed']!=ROW_SEED or len(data['geometry'])!=SHARDS*GROUPS
            or pre.fingerprint(data['geometry'])!=data['geometry_sha256']):
        raise ValueError('Unexpected transition validation frame')
    return [(n,source.Group(g,f,c)) for n,g,f,c in data['geometry']]


def reserved_rows():
    return set().union(*(sampled_rows(n,g) for n,g in geometry()))


def eligible_groups(state):
    import audit_literary_ratings as literary
    import audit_spelling_coverage as spelling
    import benchmark_projected_lm as projected
    import commercial_context_audit as commercial
    import compare_precision_coverage as coverage
    import search_fiction_chapters as fiction
    import spelling_rescue
    import directory_boilerplate_study
    docs=PLAN.parent
    raw=lambda p:json.loads(p.read_bytes())
    early=raw(docs/'actual-candidate-audit.json')['groups']
    cache=raw(docs/'guarded-cache-benchmark.json')['measurements']
    encoding=raw(docs/'reversible-encoding-study.json')['held_out']['groups']
    checked=pre.checked_development_rows()
    for seed,width,count,tail in [(20261119449,500,48,False),(20261119459,1250,64,False)]:
        for b in random.Random(seed).sample(range(source.POPULATION//width),count):
            checked.update(range(b*width,(b+1)*width))
    for args in [(20261120,500,True),(20261119202,3000,False)]:
        checked.update(spelling.frame_offsets(args[0],args[1],set(),include_tail=args[2])[0])
    ordered=sorted(checked)
    directory=state/'candidate-05-precision/candidates'
    polished=state/'candidate-04-polished/candidates'
    settings,policy=audit.policy(directory)
    _, parent=audit.policy(polished)
    if policy!=pre.PRECISION:
        raise ValueError('Wrong precision policy')
    for shard in source.shards()[:SHARDS]:
        n=shard.number
        if not (directory/'provenance'/f'{n:03d}.json').is_file():
            raise ValueError('Only verified completed precision shards can enter validation')
        frame=manifest.expected_frame(settings,shard)
        blocked=set(pre.selected_groups(shard,settings))
        blocked.update(audit.frame_group(shard,settings,**mode)[0] for mode in ({},{'prospective':True},{'final':True}))
        blocked.update((audit.register_group(shard)[0],coverage.group_number(shard,settings),min(frame)))
        survey,second=fiction.draw(shard)
        blocked.update((survey,second))
        second=random.Random(f'forms:{source.REVISION}:{spelling_rescue.SEED}:{n}').randrange(shard.groups-1)
        blocked.add(second+(second>=survey))
        blocked.add(random.Random(f'directories:{directory_boilerplate_study.SEED}:{source.REVISION}:{n}').randrange(shard.groups))
        blocked.update(x['group'] for x in early+cache if x['shard']==n)
        blocked.update(g for s,g in encoding if s==n)
        blocked.update({1:(1447,),2:(1507,)}.get(n,()))
        lit=state/'literary-frame/expanded-v2/cache'/literary.PLAN/'baseline'/f'{n:03d}.json'
        checkpoint=raw(lit)
        if (checkpoint['identity']['plan']!=literary.PLAN or checkpoint['identity']['shard']!=n
                or checkpoint['sha256']!=pre.fingerprint([checkpoint['identity'],checkpoint['data']])):
            raise ValueError('Literary review reservation differs')
        blocked.update(checkpoint['data']['hit_groups'])
        with manifest.ShardManifest(polished,shard,parent,readonly=True) as old:
            nonempty=[r[0] for r in old.db.execute('SELECT group_id FROM groups WHERE selections>0 ORDER BY group_id')]
        shuffled=nonempty.copy()
        random.Random(commercial.rank('groups',n)).shuffle(shuffled)
        blocked.update(shuffled[:2])
        if n in projected.SHARDS:
            blocked.add(random.Random(f'projection:{projected.SEED}:{n}').choice(nonempty))
        choices=[]
        with manifest.ShardManifest(directory,shard,policy,readonly=True) as saved:
            for g in sorted(frame-blocked):
                first,count=saved.db.execute('SELECT first_row,rows FROM groups WHERE group_id=?',(g,)).fetchone()
                i=bisect.bisect_left(ordered,first)
                if count>=ROWS and (i==len(ordered) or ordered[i]>=first+count):
                    choices.append((n,g,first,count))
        yield n, choices


def plan(state):
    result=[]
    for n,choices in eligible_groups(state):
        rng=random.Random(f'wrap-groups:{source.REVISION}:{GROUP_SEED}:{n}')
        result.extend(sorted(rng.sample(choices,GROUPS)))
    _, policy=audit.policy(state/'candidate-05-precision/candidates')
    rows=set().union(*(sampled_rows(n,source.Group(g,f,c)) for n,g,f,c in result))
    return dict(revision=source.REVISION,policy=policy,group_seed=GROUP_SEED,row_seed=ROW_SEED,
                rows_per_group=ROWS,geometry=result,geometry_sha256=pre.fingerprint(result),
                frame_sha256=pre.fingerprint(sorted(rows)),documents=len(rows))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('state',type=Path)
    parser.add_argument('--output',required=True,type=Path)
    args=parser.parse_args()
    args.output.write_text(json.dumps(plan(args.state),indent=2,sort_keys=True)+'\n')
