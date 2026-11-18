"""Development-only comparison of alternate grammatical endings on two pre-reserved cohorts."""
import argparse
import hashlib
import json
import re
import stat
from collections import Counter, defaultdict
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

import audit_colloquial_spellings as spelling
import audit_final_selection as audit
import body_length
import body_recovery
import body_selection
import collect_selection
import coverage_final
import line_wrap_profile
import precision_policy
import privacy_screen
import refine_selection
import selection_manifest as manifest
import source_snapshot as source
import surface_polish
import tutoring_reuse
from projected_parquet import ProjectedShardReader


SEED = 20261119947
FORMS = spelling.RARE
# Preserve every source character. Only a finite-predicate probe may ignore a suffix.
SUFFIX = re.compile(r'(?<=[ぁ-ゖ])[ー〜～]{1,2}$|(?<=[ぁ-ゖ])[ぁぃぅぇぉ]{1,2}$|(?<=[ぁ-ゖ一-龯])っ[っッ]?$')


class ExpressivePredicate:
    def __init__(self, original):
        self.original = original

    def search(self, stem):
        ordinary = self.original.search(stem)
        if ordinary:
            return ordinary
        end = SUFFIX.search(stem)
        return self.original.search(stem[:end.start()]) if end else None


@contextmanager
def alternative_endings():
    with (patch.object(body_selection, 'PREDICATE', ExpressivePredicate(body_selection.PREDICATE)),
          patch.object(body_recovery, 'CLEAR_END', ExpressivePredicate(body_recovery.CLEAR_END))):
        yield


def trial_rank(*parts):
    return hashlib.sha256(manifest.canonical([SEED, source.REVISION, *parts])).hexdigest()


def old_shown(winners):
    used = set()
    arms = (*spelling.PANEL, *spelling.CLAUSE, *('source_' + x for x in FORMS))
    for arm in arms:
        people = sorted((v, row) for row, v in winners[arm].items() if row not in used)
        used.update(row for _, row in people[:2])
    used.update(winners['question_exclamation_before_close_quote'])
    return used


def remember_old(winners, arm, row, part):
    rank = spelling.key(row, part, arm)
    if rank < winners[arm].get(row, 'z'):
        winners[arm][row] = rank


def precision_for_page(chooser, live, record, saved, survivors):
    # A persisted Q5 entry outside its explicit fluency exceptions proves that flags(text) was false.
    # Otherwise, when a non-rescued Q4 entry passes all other Q5 checks but Q5 omits it, flags was true.
    text = record['text']
    page = hashlib.sha256(text.encode()).hexdigest()
    exempt = chooser.rescued.get(page, ())
    q5_before_fluency = set(chooser.choose(record, saved))
    existing = set(survivors)
    possible = {e for e in q5_before_fluency if (e.start,e.end,e.digest) not in exempt}
    if possible:
        passed = bool(possible & existing)
        if existing != (q5_before_fluency if passed else q5_before_fluency - possible):
            raise ValueError('Actual precision evidence disagrees with the fixed source decision')
        return passed, 'actual_q5_witness'
    return not live().fluency_screen.flags(text), 'model_replay'


class FixedFluency:
    def __init__(self, rejected=False):
        self.rejected = rejected

    def flags(self, text):
        return self.rejected


def measure(state, *, semantic_model=None, precision_model=None, on_capped=None):
    semantic_model = semantic_model or state/'models/ruri-v3-30m'
    precision_model = precision_model or state/'models/rinna-gpt2-xsmall-int8'
    q4 = state/'candidate-04-polished/candidates'
    q5 = state/'candidate-05-precision/candidates'
    guarded_settings = json.loads((q4/'base-policy.json').read_bytes())
    q4set, q4id = audit.policy(q4)
    settings, q5id = audit.policy(q5)
    if (q5id != spelling.pre.PRECISION or q4id != settings['base_policy']
            or settings['rules_sha256'] != precision_policy.rule_hashes()
            or refine_selection.recipe(guarded_settings,qualify=True,model_directory=semantic_model,
                                       final_checks=True) != q4set):
        raise ValueError('Different selection policy, model assets or rule versions')
    source_cap = guarded_settings['document_cap']['limit']
    cap_seed = guarded_settings['document_cap']['seed']
    catalog = source.shards()
    chosen = precision_policy.PrecisionPolicy(FixedFluency())
    refused = precision_policy.PrecisionPolicy(FixedFluency(True))
    model = []
    def live():
        if not model:
            model.append(precision_policy.load(settings,precision_model))
        return model[0]
    rules = tutoring_reuse.load_registry()
    totals = Counter()
    # No source text is written. Contexts only need to stay in memory until the blind panel is rated.
    contexts = {}
    support = defaultdict(lambda:defaultdict(list))
    old = {}
    all_rows = set()
    for cohort in ('primary','additional'):
        old[cohort] = defaultdict(dict)
        geometry = spelling.geometry_for(cohort,q5,settings,q5id)
        for n, groups in sorted(geometry.items()):
            sh = catalog[n]
            with (ProjectedShardReader(sh) as reader, manifest.ShardManifest(q4,sh,q4id,readonly=True) as before,
                  manifest.ShardManifest(q5,sh,q5id,readonly=True) as after):
                for g, rows in groups:
                    if g.number == audit.frame_group(sh,settings,final=True)[0] or rows & all_rows:
                        raise ValueError('Development cohort differs from its reserved geometry')
                    all_rows.update(rows)
                    geo, prior = audit.block(before,g.number)
                    new_geo, current = audit.block(after,g.number)
                    if geo != g or new_geo != g or reader.groups[g.number] != g:
                        raise ValueError('Source geometry differs from the manifest')
                    byrow, kept = defaultdict(list), defaultdict(set)
                    for e in prior:
                        if e.row in rows: byrow[e.row].append(e)
                    for e in current:
                        if e.row in rows: kept[e.row].add(e)
                    for row, rec in reader.rows(g.number,columns=('text','url')):
                        if row not in byrow: continue
                        text = rec['text']
                        if (not audit.allowed_source(text,settings) or chosen.privacy_hold(text)
                                or privacy_screen.private_spans(text)):
                            continue
                        parts, hidden = audit.evidence(rec)
                        if hidden: continue
                        totals['cleared_q4_pages'] += 1
                        totals['source_fragments'] += len(parts)
                        candidates = {}
                        for i,p in enumerate(parts):
                            names = set(spelling.labels(p.text))
                            entry = manifest.Entry.from_text(row,p.start,p.end,text)
                            if entry in kept[row]:
                                for arm in names.intersection((*spelling.PANEL,*spelling.CLAUSE)):
                                    remember_old(old[cohort],arm,row,p)
                            for arm in names.intersection(FORMS):
                                remember_old(old[cohort],'source_'+arm,row,p)
                                candidates[i] = (arm,entry)
                        if not candidates: continue
                        site = coverage_final.site_hash(rec['url'])
                        reason = surface_polish.reasons(text,parts,hidden)
                        blocked = {i for i,hits in reason.items() if hits & surface_polish.SELECTED_REASONS}
                        passed, basis = precision_for_page(chosen,live,rec,byrow[row],kept[row])
                        totals[basis] += 1
                        policy = chosen if passed else refused
                        q5_extra = set(policy.choose(rec,[e for i,(arm,e) in candidates.items() if i not in blocked]))
                        locality = tutoring_reuse.matched_spans(rec,rules)
                        with alternative_endings():
                            same, masks = body_length.evaluate_document(text)
                            if same != parts: raise ValueError('Changing only grammar must preserve every original offset')
                            eligible = masks['guarded']
                            capped = set(collect_selection._cap_spans(row,[(parts[i].start,parts[i].end)
                                           for i in sorted(eligible)],source_cap,cap_seed))
                            # Any saved Q4 entry proves the source-level semantic campaign check passed;
                            # all remaining original Q4 checks, including masked-neighbor reevaluation, run here.
                            post_q4 = set(refine_selection.choose(rec,[e for i,(_,e) in candidates.items() if i in eligible],
                                                                 qualify=True,final_checks=True))
                        for i,(arm,e) in candidates.items():
                            stages = ['all_matching']
                            if e in kept[row]: raise ValueError('A structurally terminal match was already saved')
                            passes_final = (e in q5_extra and not line_wrap_profile.flags(parts,hidden,i,text)
                                            and (e.start,e.end) not in locality)
                            if passes_final: stages.append('all_matching_final_checks')
                            if i in eligible: stages.append('alternate_guarded')
                            if e in post_q4 and passes_final:
                                stages.append('alternate_final_checks')
                                if (e.start,e.end) in capped:
                                    stages.append('alternate_doc_cap3')
                                    if on_capped:
                                        on_capped(arm,e,rec,len(byrow[row]),kept[row])
                            for stage in stages: support[stage][arm].append((row,site))
                            if (cohort!='primary' or n>=4) and passes_final:
                                group = 'grammar' if 'alternate_final_checks' in stages else 'unrestricted_only'
                                # Holding only a limited, transient view for the in-memory blind assessment.
                                neighbors = [p.text for p in parts[max(0,i-2):i]][-2:]
                                following = [p.text for p in parts[i+1:i+3]]
                                contexts[(row,e.start,e.end)] = (cohort,group,arm,neighbors,parts[i].text,following)
    if (len(all_rows),totals['cleared_q4_pages'],totals['source_fragments']) != (11104,3129,147892):
        raise ValueError('Published development cohorts failed to reproduce')
    known = set.union(*(old_shown(w) for w in old.values()))
    byarm = defaultdict(list)
    for k,(cohort,g,a,*_) in contexts.items():
        if k[0] not in known: byarm[g,a].append(k)
    reviewed, used_rows = [], set()
    for g in ('grammar','unrestricted_only'):
        for a in FORMS:
            order = sorted(byarm[g,a],key=lambda k:trial_rank('sample',g,a,*k))
            count = 0
            for k in order:
                if k[0] in used_rows: continue
                reviewed.append(k); used_rows.add(k[0]); count += 1
                if count == 12: break
    reviewed.sort(key=lambda k:trial_rank('mix',*k))
    counts = {stage:{arm:[len(data),len({r for r,_ in data}),len({s for _,s in data if s})]
                     for arm,data in byform.items()} for stage,byform in support.items()}
    result = {'source':source.REVISION,'q4':q4id,'q5':q5id,'seed':SEED,'rows':len(all_rows),'totals':dict(totals),
              'columns':['occurrences','documents','coarse_sites'],'forms':list(FORMS),'stages':counts,
              'review_draw_sha256':trial_rank('draw',reviewed),'reviewed':len(reviewed)}
    return result, [contexts[k] for k in reviewed]


def present(rows):
    return '\n'.join(f'{i+1}  {json.dumps([s[-230:] for s in before],ensure_ascii=False)}  ◆ {s} ◆  '
                     f'{json.dumps([v[:230] for v in after],ensure_ascii=False)}'
                     for i,(_,_,_,before,s,after) in enumerate(rows))


def classify(rows, ratings):
    labels = ratings.strip().split()
    allowed = {'u','b','i','s','n','m','?','p'}
    if len(labels)!=len(rows) or set(labels)-allowed:
        raise ValueError('Enter exactly one blind verdict per displayed occurrence')
    byarm = defaultdict(lambda:defaultdict(Counter))
    for (_,g,a,*_),value in zip(rows,labels): byarm[g][a][value]+=1
    return {g:{a:dict(v) for a,v in group.items()} for g,group in byarm.items()}


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('state',type=Path)
    cli.add_argument('--semantic-model',type=Path)
    cli.add_argument('--precision-model',type=Path)
    cli.add_argument('--output',type=Path,required=True)
    cli.add_argument('--review',action='store_true')
    cli.add_argument('--peer-fifo',type=Path)
    args = cli.parse_args()
    data, panel = measure(args.state,semantic_model=args.semantic_model, precision_model=args.precision_model)
    print('Ready',data['reviewed'],flush=True)
    if args.review:
        if args.peer_fifo:
            if not stat.S_ISFIFO(args.peer_fifo.stat().st_mode): raise ValueError('Use a private FIFO')
            with args.peer_fifo.open('w') as peer: peer.write(present(panel)+'\n')
        print(present(panel),flush=True)
        data['verdicts'] = classify(panel,input('Blind labels > '))
        if args.peer_fifo:
            data['second_verdicts'] = classify(panel,input('Independent blind labels > '))
    args.output.write_text(json.dumps(data,ensure_ascii=False,sort_keys=True,indent=2)+'\n')
