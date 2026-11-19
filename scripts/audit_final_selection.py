"""Draw privacy-screened retained and rejected samples bound to a complete selection inventory."""

import argparse
import bisect
import hashlib
import json
import platform
import random
import subprocess
import sys
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from functools import cache
from pathlib import Path

import collect_selection
import passage_methods
import privacy_context
import selection_manifest as manifest
import source_snapshot as source
import source_qualification

FRAME_SEED = 20261119551
DRAW_SEED = 20261119552
FINAL_FRAME_SEED = 20261119601
FINAL_DRAW_SEED = 20261119602
PROSPECTIVE_FRAME_SEED = 20261119631
PROSPECTIVE_DRAW_SEED = 20261119632
PROSPECTIVE_PER_SHARD = 8
PER_SHARD = 12
RATE_LABELS = {'usable','spam','boundary','interface','non_sentence','malformed','encoding','uncertain','privacy'}


def register_group(shard):
    survey = set(collect_selection.frame_groups(shard,2026111917,1000000))
    groups = sorted(set(collect_selection.frame_groups(shard,2026111917,64))-survey)
    rng = random.Random(f'register-audit-v1:20261119431:{source.REVISION}:{shard.number}')
    return rng.choice(groups),rng


@cache
def register_prior_exclusions():
    from compare_selection import frames
    return set().union(*frames())


def register_overlap(shard,group):
    number,rng = register_group(shard)
    if group.number!=number:
        return set()
    population=[r for r in range(group.first_row,group.first_row+group.rows) if r not in register_prior_exclusions()]
    return set(rng.sample(population,min(24,len(population))))


def frame_group(shard, recipe, *, final=False,prospective=False):
    if final and prospective:
        raise ValueError("Final and prospective frames are distinct")
    groups = set(manifest.expected_frame(recipe,shard))
    # Avoid the previously inspected 24-document register panel as well as the first underlying survey.
    survey = set(collect_selection.frame_groups(shard,2026111917,1000000))
    register,_ = register_group(shard)
    groups.discard(register)
    available = sorted(groups-survey)
    if not available:
        raise ValueError('No independently sampled group in declared frame')
    gen = random.Random(f'final-quality-v1:{FRAME_SEED}:{source.REVISION}:{shard.number}')
    preflight=gen.choice(available)
    if not final and not prospective:
        return preflight,gen
    available.remove(preflight)
    independent=random.Random(f'final-quality-v2:{FINAL_FRAME_SEED}:{source.REVISION}:{shard.number}')
    reserved=independent.choice(available)
    if not prospective:
        return reserved,independent
    available.remove(reserved)
    early=random.Random(f'prospective-quality-v1:{PROSPECTIVE_FRAME_SEED}:{source.REVISION}:{shard.number}')
    # The last, much shorter shard has exactly three assessed groups. Reuse the
    # register group there, sampling only documents outside the earlier register panel.
    if not available and register in manifest.expected_frame(recipe,shard):
        available=[register]
    return early.choice(available),early


def bounded_tuning_rows():
    from review_selection_sample import audit_frame
    frames=((20261119421,16,24),(20261119431,16,24),(20261119441,16,24),
            (20261119461,24,32),(20261119531,12,32),(20261119568,36,48))
    from compare_selection import frames as comparison_frames
    return set().union(*comparison_frames(),*(audit_frame(*f) for f in frames))


def precision_smoke_rows(shard,group,settings,ignored):
    if shard.number not in {0,2} or group.number!=min(manifest.expected_frame(settings,shard)):
        return set()
    population=[r for r in range(group.first_row,group.first_row+group.rows) if r not in ignored]
    rng=random.Random(f'precision-smoke:20261119719:{source.REVISION}:{shard.number}')
    return set(rng.sample(population,min(len(population),32)))


@cache
def reviewed_substitute_rows():
    evidence = Path(__file__).resolve().parents[1] / 'docs' / 'technical-news-survivors.json'
    data = json.loads(evidence.read_bytes())
    rows = data['inspected_source_rows']
    if (data['revision'] != source.REVISION or rows != sorted(set(rows))
            or hashlib.sha256(manifest.canonical(rows)).hexdigest()
            != '996ac349b760a945c5318c860eef2f29db1ee476522667f6ae9bfcc2cbb6428a'):
        raise ValueError('Retained substitute review exclusions differ from the inspected pages')
    return frozenset(rows)


def prior_review_rows(base, settings):
    from precision_preflight import selected_groups, document_frame
    from line_wrap_validation_frame import geometry, sampled_rows
    from line_wrap_enriched_frame import reserved_by_shard
    validation = defaultdict(dict)
    for number, group in geometry():
        validation[number][group.number] = group
    bounded=bounded_tuning_rows()
    historical=bounded|register_prior_exclusions()|reviewed_substitute_rows()
    _,digest=policy(base)
    for shard in source.shards():
        historical.update(reserved_by_shard().get(shard.number, ()))
        pre,pre_rng=frame_group(shard,settings)
        prospect,prospect_rng=frame_group(shard,settings,prospective=True)
        reg,_=register_group(shard)
        with manifest.ShardManifest(base,shard,digest,readonly=True) as source_manifest:
            production = selected_groups(shard, settings)
            groups={reg,pre,prospect,*production,*validation[shard.number]}
            if shard.number in {0,2}:
                groups.add(min(manifest.expected_frame(settings,shard)))
            for n in groups:
                first,count=source_manifest.db.execute('SELECT first_row,rows FROM groups WHERE group_id=?',(n,)).fetchone()
                group=source.Group(n,first,count)
                if n in validation[shard.number]:
                    if group != validation[shard.number][n]:
                        raise ValueError("Line-wrap review frame differs from source metadata")
                    historical.update(sampled_rows(shard.number, group))
                if n in production:
                    historical.update(document_frame(shard.number, group))
                used=register_overlap(shard,group)
                historical.update(used)
                historical.update(precision_smoke_rows(shard,group,settings,bounded))
                if n==pre:
                    historical.update(pre_rng.sample(range(first,first+count),min(PER_SHARD,count)))
                if n==prospect:
                    available=[r for r in range(first,first+count) if r not in bounded and r not in used]
                    historical.update(prospect_rng.sample(available,min(PROSPECTIVE_PER_SHARD,len(available))))
    return historical


def supplemental_approvals(directory, settings):
    if 'supplement_sha256' not in settings:
        return []
    approved = json.loads((directory/'supplements.json').read_bytes())
    if (hashlib.sha256(manifest.canonical(approved)).hexdigest() != settings['supplement_sha256']
            or approved['revision'] != settings['source']):
        raise ValueError('Supplement approvals differ from the assembled selection')
    return approved['entries']


def additional_final_reservations(settings, approvals=()):
    # An earlier whole-page reading also disqualifies other sentences from the same page.
    rows = {entry['row'] for entry in approvals}
    if not settings.get("pre_cap_locality"):
        return rows
    import tutoring_reuse
    rows.update(tutoring_reuse.reserved_rows())
    if settings.get("pre_cap_line_wrap"):
        import raspberry_pi_review_reservation
        rows.update(raspberry_pi_review_reservation.reserved_rows())
    return rows


def final_review_history(base, base_settings, settings, approvals):
    from context_review_history import reserved_rows as contextual_rows
    from supplement_review_frames import reserved_rows as discovery_rows
    historical = prior_review_rows(base, base_settings)
    historical.update(additional_final_reservations(settings, approvals))
    historical.update(contextual_rows())
    historical.update(discovery_rows())
    return historical


def read_audit_shard(shard,settings,forbidden,*,final=False,prospective=False,additional_exclusions=()):
    group_id,gen=frame_group(shard,settings,final=final,prospective=prospective)
    amount=PROSPECTIVE_PER_SHARD if prospective else PER_SHARD
    with source.open_shard(shard,read_ahead=0) as reader:
        group=reader.groups[group_id]
        excluded=forbidden|register_overlap(shard,group) if prospective else forbidden
        if final:
            from line_wrap_enriched_frame import reserved_by_shard
            excluded=excluded|precision_smoke_rows(shard,group,settings,forbidden)|reviewed_substitute_rows()
            excluded=excluded.union(reserved_by_shard().get(shard.number, ()), additional_exclusions)
        available=[r for r in range(group.first_row,group.first_row+group.rows) if r not in excluded]
        rows=set(gen.sample(available,min(amount,len(available))))
        records={r:v for r,v in reader.rows(group_id,('text','url')) if r in rows}
        if set(records)!=rows:
            raise ValueError('Pinned source group yielded an incomplete audit frame')
    return shard.number,group,records


def fetch_frame(settings, workers=4, *, final=False,prospective=False,additional_exclusions=()):
    forbidden=bounded_tuning_rows() if (final or prospective) else set()
    if additional_exclusions and not final:
        raise ValueError("Additional final reservations only apply to the assembled release")
    def fetch(shard):
        return read_audit_shard(shard,settings,forbidden,final=final,prospective=prospective,additional_exclusions=additional_exclusions)
    docs,geometry={},{}
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for number,group,items in pool.map(fetch,source.shards()):
            docs.update(items)
            geometry[number]=group
    return docs,geometry


def base_eligible(base,rules,records):
    worker = Path(__file__).with_name('audit_base_eligibility.py')
    proc = subprocess.run([sys.executable,'-B',str(worker),str(rules),str(base/'policy.json')],
                          input=json.dumps([(r,v['text']) for r,v in sorted(records.items())]).encode(),
                          stdout=subprocess.PIPE,check=True)
    return {r:(set(map(tuple,eligible)),set(map(tuple,capped))) for r,eligible,capped in json.loads(proc.stdout)}


def policy(directory):
    settings=json.loads((directory/'policy.json').read_bytes())
    return settings,hashlib.sha256(manifest.canonical(settings)).hexdigest()


def block(handle, group_id):
    import zlib
    result=handle.db.execute('SELECT first_row,rows,disposition,selections,digest,spans FROM groups WHERE group_id=?',(group_id,)).fetchone()
    if not result:
        raise ValueError('Audit requires a completed source group')
    first,rows,stage,count,digest,compressed=result
    if stage!='assessed':
        raise ValueError('An audit row is outside the assessed frame')
    group=source.Group(group_id,first,rows)
    raw=zlib.decompress(compressed)
    if hashlib.sha256(raw).digest()!=digest:
        raise ValueError('Audit found a damaged span block')
    entries=list(manifest._ordered(group,manifest._decode(group,raw)))
    if len(entries)!=count:
        raise ValueError('Audit span count differs')
    return group,entries


def frame_entries(directory,geometry,requested):
    _,digest=policy(directory)
    data=defaultdict(list)
    for shard in source.shards():
        with manifest.ShardManifest(directory,shard,digest,readonly=True) as stored:
            wanted=geometry[shard.number]
            actual,entries=block(stored,wanted.number)
            if actual!=wanted:
                raise ValueError('Audit geometry does not match the original source')
            for e in entries:
                if e.row in requested:
                    data[e.row].append(e)
    return data


def fresh_retained_frame(directory, count, seed, excluded_rows):
    """Draw uniformly from occurrences on eligible pages of the verified FineWeb2 inventory."""
    _, digest = policy(directory)
    inventory = manifest._inventory(directory, digest, False, workers=3)
    if not isinstance(excluded_rows, (set, frozenset)):
        excluded_rows = frozenset(excluded_rows)
    historical = sorted(excluded_rows)
    starts = []
    groups = []
    eligible = total = 0
    for shard, summary in zip(source.shards(), inventory['shards'], strict=True):
        shard_count = 0
        with manifest.ShardManifest(directory, shard, digest, readonly=True) as stored:
            nonempty = stored.db.execute(
                'SELECT group_id, first_row, rows, selections FROM groups WHERE selections > 0 ORDER BY group_id'
            )
            for number, first, rows, selections in nonempty:
                shard_count += selections
                fresh = selections
                pos = bisect.bisect_left(historical, first)
                if pos < len(historical) and historical[pos] < first + rows:
                    _, entries = block(stored, number)
                    fresh -= sum(e.row in excluded_rows for e in entries)
                if fresh:
                    starts.append(eligible)
                    groups.append((shard, number, fresh))
                    eligible += fresh
        if shard_count != summary['sentences']:
            raise ValueError('Global retained draw used different shard counts')
        total += shard_count
    if total != inventory['sentences']:
        raise ValueError('FineWeb2 population differs from its occurrence inventory')

    # Every eligible occurrence owns exactly one rank, including multiple spans on a page.
    ranks = sorted(random.Random(seed).sample(range(eligible), min(count, eligible)))
    hits = defaultdict(lambda: defaultdict(list))
    for rank in ranks:
        index = bisect.bisect_right(starts, rank) - 1
        shard, number, fresh = groups[index]
        hits[shard][number, fresh].append(rank - starts[index])
    sampled = []
    for shard, group_hits in hits.items():
        with manifest.ShardManifest(directory, shard, digest, readonly=True) as stored:
            for (number, fresh), ordinals in group_hits.items():
                _, entries = block(stored, number)
                available = [e for e in entries if e.row not in excluded_rows]
                if len(available) != fresh:
                    raise ValueError('Eligible retained group changed during sampling')
                sampled.extend(available[i] for i in ordinals)
    random.Random(seed + 1).shuffle(sampled)
    draw = {'total_occurrences': total, 'eligible_after_prior_review': eligible,
            'excluded_by_prior_review': total - eligible, 'drawn': len(sampled), 'draw_seed': seed}
    return inventory, sampled, draw


def retained_frame(directory, count, seed):
    """Return the original unrestricted draw for callers replaying earlier studies."""
    inventory, sampled, _ = fresh_retained_frame(directory, count, seed, frozenset())
    return inventory, sampled


def random_draw(pool,amount,seed):
    gen=random.Random(seed)
    return gen.sample(pool,min(amount,len(pool)))


def evidence(record):
    parts=list(passage_methods.source_fragments(record['text']))
    hidden=privacy_context.withheld_fragment_indices(record['text'],parts)
    return parts,hidden


def external_population(directory,settings,inventory):
    digest=settings.get('external_selection_sha256')
    fineweb2=inventory['sentences']
    if not digest:
        if (inventory.get('external_sentences',0) or inventory.get('external_sources',0)
                or inventory.get('total_sentences',fineweb2)!=fineweb2):
            raise ValueError('Reported external population lacks an approved companion')
        return {'separate_review':False,'sentences':0,'sources':0}
    import external_selection
    data=json.loads((directory/'external-selection.json').read_bytes())
    if hashlib.sha256(manifest.canonical(data)).hexdigest()!=digest:
        raise ValueError('External stratum content differs from the approved policy')
    result=external_selection.verify(data,replay=False)
    if (result['sentences']!=inventory['external_sentences'] or result['sources']!=inventory['external_sources']
            or inventory['total_sentences']!=fineweb2+result['sentences']):
        raise ValueError('External reviewed amounts differ from the frozen inventory')
    return {'separate_review':True,'selection_sha256':digest,'sentences':result['sentences'],'sources':result['sources']}


def allowed_source(text,settings):
    if not source_qualification.qualifies_source(text):
        return False
    if 'final_checks' in settings:
        import personal_source_review
        import youth_source_review
        return not (youth_source_review.needs_youth_privacy_review(text)
                    or personal_source_review.needs_personal_source_review(text))
    return True


def precision_replay(directory,rules,model,python,records,entries):
    worker=Path(__file__).with_name('audit_precision_eligibility.py')
    command=[str(python or sys.executable),'-B',str(worker),str(rules),str(directory/'policy.json')]
    if model is not None:
        command.append(str(model))
    rows=[[row,rec,[(e.start,e.end) for e in entries.get(row,())]] for row,rec in sorted(records.items())]
    run=subprocess.run(command,input=json.dumps(rows).encode(),stdout=subprocess.PIPE,check=True)
    result={row:(held,set(map(tuple,spans))) for row,held,spans in json.loads(run.stdout)}
    if set(result)!=set(records):
        raise ValueError('Precision audit failed to cover its complete input')
    return result


def validate_precision_chain(refinement,precision,directory):
    settings,digest=policy(precision)
    base,base_hash=policy(refinement)
    if (settings.get('method')!='precision_refinement' or settings.get('base_policy')!=base_hash
            or settings.get('source')!=base.get('source') or settings.get('frame_recipe')!=base.get('frame_recipe')
            or json.loads((precision/'base-policy.json').read_bytes())!=base):
        raise ValueError('The precision candidate must descend from the archived qualified candidate')
    if directory is not None and policy(directory)[0].get('base_policy')!=digest:
        raise ValueError('The occurrence cap must descend from the precision stage')
    return digest


def verified_line_wrap_exclusions(mask_dir, precision, precision_hash, final, proof, *, inventory=None):
    """Check each saved veto against the actual precision and final inventories."""
    import line_wrap_mask
    if inventory is None:
        inventory = manifest._inventory(precision, precision_hash, False)
    if line_wrap_mask.verify(mask_dir, precision, precision_hash, inventory) != proof:
        raise ValueError('Line-wrap evidence differs from the final policy')
    _, final_hash = policy(final)
    rejected = set()
    for shard in source.shards():
        with (line_wrap_mask.open_shard(mask_dir, precision, shard, precision_hash) as mask,
              manifest.ShardManifest(precision, shard, precision_hash, readonly=True) as before,
              manifest.ShardManifest(final, shard, final_hash, readonly=True) as after):
            for number in mask.nonempty_groups():
                group, original = block(before, number)
                removed = set(original).difference(mask.for_group(group, original))
                final_group, selected = block(after, number)
                if group != final_group or not removed or not removed.isdisjoint(selected):
                    raise ValueError('A recorded boundary omission conflicts with the final selection')
                rejected.update(removed)
    if len(rejected) != proof['excluded']:
        raise ValueError('Boundary omissions differ from the recorded total')
    return rejected


def disposition(span,qualified,capped,source_quality,precision_quality,line_wrap=False,locality=False):
    if span not in qualified:
        return 'quality_excluded'
    if span not in capped:
        return 'document_cap_omitted'
    if span not in source_quality:
        return 'downstream_quality_excluded'
    if precision_quality is not None and span not in precision_quality:
        return 'precision_quality_excluded'
    if line_wrap:
        return 'line_wrap_excluded'
    if locality:
        return 'locality_excluded'
    return 'identical_surface_omitted'


def replay(base,rules,records,geometry,*,final=None,pre_cap=None,stage_rules=None,model=None,stage_python=None,retained_count=120,prospective=False,
           precision=None,precision_rules=None,precision_model=None,precision_python=None,line_wrap_masks=None,locality_mask=None):
    if final and prospective:
        raise ValueError("Use a separate final and prospective review")
    base_settings,base_hash=policy(base)
    if not pre_cap or not stage_rules or not model:
        raise ValueError('The pinned pre-cap candidate, its archived scripts and model directory are required')
    if bool(precision)!=bool(precision_rules):
        raise ValueError('A precision stage needs both its candidates and archived rule directory')
    if precision and not final:
        raise ValueError('Saved precision-stage QA needs an assembled candidate')
    precision_hash=validate_precision_chain(pre_cap,precision,final) if precision else None
    refinement=policy(pre_cap)[0]
    for module,field in ((source_qualification,'source_qualification_sha256'),(privacy_context,'privacy_context_sha256')):
        if hashlib.sha256(Path(module.__file__).read_bytes()).hexdigest()!=refinement.get(field):
            raise ValueError('Current privacy screens differ from the actual candidate policy')
    if set(records)==set() or len(geometry)!=len(source.shards()):
        raise ValueError('Rejected sample must include every source shard')
    if 'final_checks' in refinement:
        declared=refinement['final_checks']['rules_sha256']
        for name in ('youth_source_review.py','personal_source_review.py'):
            if hashlib.sha256(Path(__file__).with_name(name).read_bytes()).hexdigest()!=declared.get(name):
                raise ValueError('Final whole-source privacy overlay differs from the candidate')
    public={r:v for r,v in records.items() if allowed_source(v['text'],refinement)}
    stage_entries=frame_entries(pre_cap,geometry,set(public)) if final else None
    precision_entries=None
    extra_held=set()
    if precision:
        results=precision_replay(precision,precision_rules,precision_model,precision_python,public,stage_entries)
        precision_entries=frame_entries(precision,geometry,set(public))
        for row,(held,expected) in results.items():
            stored=precision_entries.get(row,[])
            for e in stored:
                e.recover(public[row]['text'])
            if {(e.start,e.end) for e in stored}!=expected:
                raise ValueError('Archived precision replay differs from saved membership')
            if held:
                extra_held.add(row)
        public={r:v for r,v in public.items() if r not in extra_held}
    plans=base_eligible(base,rules,public)
    payload=[[r,public[r],sorted(plans[r][0])] for r in sorted(public)]
    worker=Path(__file__).with_name('audit_refined_eligibility.py')
    proc=subprocess.run([str(stage_python or sys.executable),'-B',str(worker),str(stage_rules),str(base/'policy.json'),str(pre_cap/'policy.json'),str(model)],
                        input=json.dumps(payload).encode(),stdout=subprocess.PIPE,check=True)
    qualified_map={r:set(map(tuple,spans)) for r,spans in json.loads(proc.stdout)}
    settings = policy(final)[0] if final else {}
    approvals = supplemental_approvals(final, settings)
    inspected_supplements = {(v['row'],v['start'],v['end']) for v in approvals
                             if v.get('whole_source_review') == 'accepted'}
    boundary_proof = settings.get('pre_cap_line_wrap')
    locality_proof = settings.get('pre_cap_locality')
    if bool(boundary_proof) != bool(line_wrap_masks) or (boundary_proof and not precision):
        raise ValueError('The boundary-screened final selection requires its precision input and verified line-wrap masks')
    if bool(locality_proof) != bool(locality_mask) or (locality_proof and not precision):
        raise ValueError('The locality-screened final selection requires its matching precision inventory and locality mask')
    prior_omissions = 'reviewed_omissions' in settings
    if prior_omissions and not precision:
        raise ValueError('Previously reviewed omissions require their original precision selection')
    if locality_proof or boundary_proof or prior_omissions:
        original_inventory = manifest._inventory(precision, precision_hash, False)
    if locality_proof or prior_omissions:
        import assemble_selection
        assemble_selection.verify_pre_cap_binding(settings, original_inventory, assembly=json.loads((final/'assembly.json').read_bytes()))
    boundary_omissions = set()
    if boundary_proof:
        import line_wrap_mask
        boundary_omissions = verified_line_wrap_exclusions(line_wrap_masks, precision, precision_hash, final, boundary_proof,
                                                            inventory=original_inventory)
    locality_omissions = set()
    if locality_proof:
        import audit_locality_selection
        import tutoring_reuse
        locality_rules = tutoring_reuse.load_registry()
        locality_omissions = audit_locality_selection.verified_omissions(locality_mask, precision, precision_hash, final,
                locality_proof, boundary_omissions, settings['pre_cap_locality_overlap_by_shard'], inventory=original_inventory)
    if final:
        stage_settings,_=policy(pre_cap) if pre_cap else ({},None)
        if (settings.get('method')!='limit_identical_surfaces' or not pre_cap
                or settings.get('base_policy')!=(precision_hash or policy(pre_cap)[1])
                or settings.get('frame_recipe')!=base_settings.get('frame_recipe')
                or stage_settings.get('base_policy')!=base_hash
):
            raise ValueError('Audit requires the matching source-quality and occurrence-cap manifests')
        refinement=stage_settings
    actual=frame_entries(final,geometry,set(public)) if final else None
    before=frame_entries(base,geometry,set(public)) if final else None
    pools=defaultdict(list)
    contexts={}
    for row,rec in sorted(public.items()):
        text=rec['text']
        parts,hidden=evidence(rec)
        contexts[row]=parts,hidden
        eligible,capped=plans[row]
        qualified=qualified_map[row]
        if final:
            saved=before.get(row,[])
            for e in saved: e.recover(text)
            if {(e.start,e.end) for e in saved}!=capped:
                raise ValueError('Pinned row does not replay the actual base document cap')
            pre_entries=stage_entries.get(row,[])
            for e in pre_entries: e.recover(text)
            source_quality={(e.start,e.end) for e in pre_entries}
            precision_quality=({(e.start,e.end) for e in precision_entries.get(row,[])} if precision else None)
            if not source_quality<=capped:
                raise ValueError('Quality stage reported a non-base selection before supplements')
            final_entries=actual.get(row,[])
            for e in final_entries: e.recover(text)
            kept={(e.start,e.end) for e in final_entries}
        else:
            source_quality=capped&qualified
            precision_quality=None
            kept=source_quality
        removed_by_boundary = set()
        if boundary_proof:
            removed_by_boundary = {(e.start,e.end) for e in precision_entries.get(row,[]) if e in boundary_omissions}
        removed_by_locality = set()
        if locality_proof:
            direct_locality = tutoring_reuse.matched_spans(rec, locality_rules)
            removed_by_locality = {(e.start,e.end) for e in precision_entries.get(row,[]) if e in locality_omissions}
        for i,p in enumerate(parts):
            span=(p.start,p.end)
            if locality_proof and (span in precision_quality or span in kept):
                matched = span in direct_locality
                if matched != (span in removed_by_locality) or (matched and span in kept):
                    raise ValueError('Original locality occurrence differs from the recorded decision')
            if boundary_proof and (span in precision_quality or span in kept):
                flagged = line_wrap_mask.flags(parts,hidden,i,text)
                if flagged != (span in removed_by_boundary) or (flagged and span in kept):
                    raise ValueError('Original line-wrap boundary differs from the recorded decision')
            if span in kept:
                pools['assessed_frame_retained'].append((row,i))
            elif i in hidden:
                continue
            else:
                pools[disposition(span,qualified,capped,source_quality,precision_quality,span in removed_by_boundary,span in removed_by_locality)].append((row,i))
    draw_seed=FINAL_DRAW_SEED if final else (PROSPECTIVE_DRAW_SEED if prospective else DRAW_SEED)
    chosen={name:random_draw(pools[name],n,draw_seed+offset) for offset,(name,n) in enumerate(
        [('quality_excluded',40 if prospective else 48),('document_cap_omitted',0 if prospective else 36),
         ('downstream_quality_excluded',0 if prospective else 24),('identical_surface_omitted',0 if prospective else 24)]
        +([('precision_quality_excluded',24)] if precision else []))}
    meta={'scope':'actual_complete_manifest' if final else ('prospective_policy_replay' if prospective else 'preflight_policy_replay'), 'source_revision':source.REVISION,
          'python':platform.python_version(),'audit_rule_hashes':{name:hashlib.sha256(Path(__file__).with_name(name).read_bytes()).hexdigest() for name in ('audit_final_selection.py','audit_base_eligibility.py','audit_refined_eligibility.py')},
          'base_policy_sha256':base_hash,'refinement_policy_sha256':hashlib.sha256(manifest.canonical(refinement)).hexdigest(),
          'frame_seed':FINAL_FRAME_SEED if final else (PROSPECTIVE_FRAME_SEED if prospective else FRAME_SEED),'draw_seed':draw_seed,'assessed_source_shards':len(geometry),
          'assessed_source_rows':len(records),'rows_per_shard':PROSPECTIVE_PER_SHARD if prospective else PER_SHARD,
          'source_disqualified_rows':len(records)-len(public),'source_qualification_sha256':hashlib.sha256(Path(source_qualification.__file__).read_bytes()).hexdigest(),
          'frame_geometry_sha256':hashlib.sha256(manifest.canonical([[n,g.number,g.first_row,g.rows] for n,g in sorted(geometry.items())])).hexdigest(),
          'frame_pools':{k:len(v) for k,v in sorted(pools.items())}}
    if precision:
        meta.update(precision_policy_sha256=precision_hash,precision_privacy_disqualified_rows=len(extra_held))
        meta['audit_rule_hashes']['audit_precision_eligibility.py']=hashlib.sha256(
            Path(__file__).with_name('audit_precision_eligibility.py').read_bytes()).hexdigest()
    if final:
        historical = final_review_history(base, base_settings, settings, approvals)
        if prior_omissions:
            import audit_reviewed_omissions
            meta[audit_reviewed_omissions.FIELD] = audit_reviewed_omissions.verify_live(
                pre_cap, precision, final, settings, original_inventory, historical,
                boundary_omissions | locality_omissions, approvals)
            module = Path(audit_reviewed_omissions.__file__)
            meta['audit_rule_hashes'][module.name] = hashlib.sha256(module.read_bytes()).hexdigest()
        meta['prior_source_rows_sha256'] = hashlib.sha256(manifest.canonical(sorted(historical))).hexdigest()
        if approvals:
            meta['prior_supplement_review'] = {'supplement_sha256': settings['supplement_sha256'],
                                               'distinct_documents': len({item['row'] for item in approvals})}
        if locality_proof and boundary_proof:
            import raspberry_pi_review_reservation
            meta["prior_raspberry_pi_reservation_sha256"] = raspberry_pi_review_reservation.SHA256
        if historical&records.keys():
            raise ValueError('Final rejected frame overlaps an earlier reviewed source row')
        retained_seed = draw_seed + 11
        inventory, entries, retained_draw = fresh_retained_frame(final, retained_count, retained_seed, historical)
        meta.update(actual_retained_draw_seed=retained_seed, prior_source_rows=len(historical),
                    global_retained_draw=retained_draw)

        global_panels = {'retained': entries}
        if boundary_proof:
            boundary_seed = FINAL_DRAW_SEED + 21000
            eligible = sorted((e for e in boundary_omissions if e.row not in historical),
                              key=lambda e: (e.row, e.start, e.end))
            global_panels['line_wrap_excluded'] = random_draw(eligible,24,boundary_seed)
            meta['global_line_wrap_draw'] = {'total_omitted': len(boundary_omissions),
                'eligible_after_prior_review': len(eligible), 'draw_seed': boundary_seed,
                'proof_sha256': hashlib.sha256(manifest.canonical(boundary_proof)).hexdigest()}
        if locality_proof:
            sampled, summary = audit_locality_selection.draw(locality_omissions, boundary_omissions,
                    historical, FINAL_DRAW_SEED + 22000)
            global_panels['locality_excluded'] = sampled
            meta['global_locality_draw'] = dict(summary, proof_sha256=hashlib.sha256(manifest.canonical(locality_proof)).hexdigest(),
                    prior_campaign_reservation_sha256=hashlib.sha256(tutoring_reuse.REGISTRY.with_name('tutoring-reuse-reservation.json').read_bytes()).hexdigest())
            meta['audit_rule_hashes']['audit_locality_selection.py'] = hashlib.sha256(Path(audit_locality_selection.__file__).read_bytes()).hexdigest()
        requested = {e.row for panel in global_panels.values() for e in panel}
        data=load_spans(requested-set(records))
        data.update({r:records[r] for r in requested if r in records})
        retained_precision_held=set()
        if precision:
            screening=precision_replay(precision,precision_rules,precision_model,precision_python,data,{})
            retained_precision_held={row for row,(held,_) in screening.items() if held}
        by_row={}
        global_locality_spans={}
        for panel, members in global_panels.items():
            chosen[panel] = []
            for e in members:
                rec=data[e.row]
                e.recover(rec['text'])
                if e.row not in by_row:
                    parts,raw_hidden=evidence(rec)
                    by_row[e.row]=(parts,raw_hidden,{(p.start,p.end):i for i,p in enumerate(parts)})
                    if e.row not in contexts:
                        hidden=set(raw_hidden)
                        if e.row in retained_precision_held:
                            hidden.update(range(len(parts)))
                        elif not allowed_source(rec['text'],refinement):
                            hidden |= {i for i,p in enumerate(parts) if (e.row,p.start,p.end) not in inspected_supplements}
                        contexts[e.row]=parts,hidden
                parts,raw_hidden,positions=by_row[e.row]
                index=positions[e.start,e.end]
                if boundary_proof and line_wrap_mask.flags(parts,raw_hidden,index,rec['text']) != (panel=='line_wrap_excluded'):
                    raise ValueError('Global review center does not reproduce its original boundary decision')
                if locality_proof:
                    if e.row not in global_locality_spans:
                        global_locality_spans[e.row] = tutoring_reuse.matched_spans(rec, locality_rules)
                    matched = (e.start,e.end) in global_locality_spans[e.row]
                    if matched != (e in locality_omissions) or (panel=='locality_excluded' and not matched) or (panel=='retained' and matched):
                        raise ValueError('Global review center does not reproduce the original locality decision')
                chosen[panel].append((e.row,index))
        meta.update(retained_population='FineWeb2 Japanese training occurrences on pages outside prior contextual review',
                    external_stratum=external_population(final,settings,inventory),
                    policy_sha256=inventory['policy_sha256'],inventory_sha256=hashlib.sha256(manifest.canonical(inventory)).hexdigest(),
                    total_fineweb2_retained=inventory['sentences'],pre_occurrence_cap_policy_sha256=precision_hash or policy(pre_cap)[1])
    else:
        chosen['retained']=random_draw(pools['assessed_frame_retained'],retained_count,draw_seed+11)
    return meta,chosen,contexts


def load_spans(rows):
    seq=sorted(rows)
    with ThreadPoolExecutor(max_workers=4) as pool:
        return dict(item for group in pool.map(lambda ids:list(source.selected_rows(ids,('text','url'))),
                    [seq[i:i+6] for i in range(0,len(seq),6)]) for item in group)


def show(state,pool,start=0,stop=None):
    _,chosen,contexts=state
    for rank,(row,i) in enumerate(chosen[pool][start:stop],start+1):
        parts,hidden=contexts[row]
        if i in hidden:
            print(rank,'[withheld by current privacy screen]')
            continue
        left=' '.join('[withheld]' if j in hidden else parts[j].text[-65:] for j in range(max(0,i-2),i))
        right=' '.join('[withheld]' if j in hidden else parts[j].text[:65] for j in range(i+1,min(i+3,len(parts))))
        print(rank,json.dumps([left,parts[i].text,right],ensure_ascii=False))


def report(state,labels,*,registers=None):
    meta,chosen,contexts=state
    if set(labels)!=set(chosen):
        raise ValueError('Verdicts must cover each requested audit pool')
    result=dict(meta)
    result['panels']={}
    for pool,positions in chosen.items():
        verdicts=labels[pool]
        if len(verdicts)!=len(positions) or not set(verdicts)<=RATE_LABELS:
            raise ValueError('Every drawn occurrence must have one recognized verdict')
        receipts=[]
        for (row,i),verdict in zip(positions,verdicts):
            parts,hidden=contexts[row]
            if i in hidden and verdict!='privacy':
                raise ValueError('Currently withheld center must receive the privacy disposition')
            receipt={'verdict':verdict}
            if verdict!='privacy':
                p=parts[i]
                e=manifest.Entry(row,p.start,p.end,manifest.text_digest(p.text))
                receipt['sha256']=hashlib.sha256(e.sentence_id.encode()).hexdigest()
            receipts.append(receipt)
        # Publishing even the ranks of the remaining centers would identify a withheld
        # occurrence by subtraction from this deterministic sample. Suppress this whole panel.
        blind='privacy' in verdicts
        draw_commitment=hashlib.sha256(manifest.canonical(positions)).hexdigest()
        result['panels'][pool]={'drawn':len(positions),'distinct_documents':len({r for r,i in positions}),
                                'whole_draw_sha256':draw_commitment,
                                'verdict_counts':dict(Counter(verdicts)),'aggregate_only':blind,
                                'receipts':[] if blind else receipts}
    if registers is not None:
        import register_composition
        result['register_composition']=register_composition.summarize(labels,registers)
        result['audit_rule_hashes']={**result.get('audit_rule_hashes',{}),
                                    'register_composition.py':hashlib.sha256(Path(register_composition.__file__).read_bytes()).hexdigest()}
    return result


def verify_report(state, reference):
    meta,chosen,_=state
    # A newer auditor may reproduce an earlier reviewed panel. The original code
    # hashes remain in the report; source policy, population and all draw commitments must match.
    fixed={k:v for k,v in meta.items() if k!='audit_rule_hashes'}
    if fixed!={k:v for k,v in reference.items() if k not in ('panels','audit_rule_hashes','register_composition')} or set(reference['panels'])!=set(chosen):
        raise ValueError('Source population or pool definitions changed')
    for name,positions in chosen.items():
        panel=reference['panels'][name]
        if (panel['whole_draw_sha256']!=hashlib.sha256(manifest.canonical(positions)).hexdigest()
                or panel['drawn']!=len(positions) or panel['distinct_documents']!=len({r for r,i in positions})
                or sum(panel['verdict_counts'].values())!=len(positions) or not set(panel['verdict_counts'])<=RATE_LABELS):
            raise ValueError('Recorded count differs from its source frame')
        if panel['aggregate_only']:
            if panel['receipts'] or not panel['verdict_counts'].get('privacy',0):
                raise ValueError('A privacy panel must keep only aggregate verdicts')
        else:
            labels=[r['verdict'] for r in panel['receipts']]
            one=(meta,{name:positions},state[2])
            if report(one,{name:labels})['panels'][name]!=panel:
                raise ValueError('Recorded occurrence fingerprints differ from the drawn source spans')
    if 'register_composition' in reference:
        import register_composition
        register_composition.validate(reference['register_composition'],reference['panels'])


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--base',type=Path,required=True)
    p.add_argument('--base-rules',type=Path,required=True)
    p.add_argument('--final',type=Path,help='Require a complete final inventory; otherwise preflight only')
    p.add_argument('--pre-cap',type=Path,required=True,help='Qualified refinement of the original capped base')
    p.add_argument('--stage-rules',type=Path,required=True,help='Archived qualified-stage scripts')
    p.add_argument('--model',type=Path,required=True,help='Immutable local campaign model assets')
    p.add_argument('--precision',type=Path,help='Optional saved second quality refinement')
    p.add_argument('--precision-rules',type=Path,help='Archived scripts for the second refinement')
    p.add_argument('--precision-model',type=Path,help='Optional pinned second-stage model assets')
    p.add_argument('--precision-python',type=Path,help='Interpreter for the second-stage archive')
    p.add_argument('--line-wrap-masks',type=Path,help='Verified private omission masks for an assembly with the line-wrap screen')
    p.add_argument('--locality-mask',type=Path,help='Verified private occurrence ledger for the corroborated locality campaign')
    p.add_argument('--stage-python',type=Path,help='Interpreter containing the pinned qualified-stage dependency versions')
    p.add_argument('--prospective',action='store_true',help='Draw a separate prospective frame, leaving final QA unopened')
    p.add_argument('--retained-count',type=int,default=120)
    p.add_argument('--show',choices=('retained','quality_excluded','document_cap_omitted','downstream_quality_excluded','identical_surface_omitted','precision_quality_excluded','line_wrap_excluded','locality_excluded'))
    p.add_argument('--blind-review',action='store_true',help='Review mixed retained and rejected contexts in one paged local session')
    p.add_argument('--registers',action='store_true',help='After blind quality review, label the writing form and topics of the usable centers in memory')
    p.add_argument('--review',type=Path,help='Replay a reviewed result including its inventory and every visible receipt')
    p.add_argument('--labels',type=Path,help='JSON mapping each panel to its verdicts in randomized order')
    p.add_argument('--output',type=Path,help='Save labeled counts and privacy-screened occurrence fingerprints')
    args=p.parse_args()
    if args.blind_review and (args.labels or args.show or args.review):
        p.error('--blind-review is a separate labeling mode')
    if args.registers and not args.blind_review:
        p.error('--registers requires --blind-review')
    if bool(args.labels or args.blind_review)!=bool(args.output):
        p.error('Use --output with either --labels or --blind-review')
    if args.registers:
        import register_composition
        register_composition.load_reference()
    config,_=policy(args.base)
    final_settings = policy(args.final)[0] if args.final else {}
    if bool(args.locality_mask) != bool(final_settings.get('pre_cap_locality')):
        p.error('Supply --locality-mask exactly when the final policy includes locality evidence')
    if bool(args.line_wrap_masks) != bool(final_settings.get('pre_cap_line_wrap')):
        p.error('Supply --line-wrap-masks exactly when the final policy includes boundary evidence')
    if args.locality_mask:
        if json.loads((args.locality_mask/'proof.json').read_bytes()) != final_settings['pre_cap_locality']:
            p.error('The locality ledger does not match the supplied final policy')
    extra_reservations = (final_review_history(args.base, config, final_settings, supplemental_approvals(args.final, final_settings))
                          if args.final else set())
    records,geometry=fetch_frame(config,final=bool(args.final),prospective=args.prospective,additional_exclusions=extra_reservations)
    state=replay(args.base,args.base_rules,records,geometry,final=args.final,pre_cap=args.pre_cap,stage_rules=args.stage_rules,model=args.model,stage_python=args.stage_python,retained_count=args.retained_count,prospective=args.prospective,precision=args.precision,
                 precision_rules=args.precision_rules,precision_model=args.precision_model,precision_python=args.precision_python,
                 line_wrap_masks=args.line_wrap_masks,locality_mask=args.locality_mask)
    if args.show:
        show(state,args.show)
    register_codes=None
    if args.blind_review:
        from blind_selection_review import rate
        labels=rate(state,show)
        if labels is None:
            raise SystemExit('Review cancelled before publication')
        if args.registers:
            register_codes=register_composition.rate(state,labels,show)
            if register_codes is None:
                raise SystemExit('Review cancelled before publication')
    elif args.labels:
        labels=json.loads(args.labels.read_bytes())
    if args.output:
        result=report(state,labels,registers=register_codes)
        verify_report(state,result)
        manifest._publish(args.output,manifest.canonical(result)+b'\n')
    if args.review:
        reference=json.loads(args.review.read_bytes())
        verify_report(state,reference)
    print(json.dumps(state[0]))


if __name__=='__main__':
    main()
