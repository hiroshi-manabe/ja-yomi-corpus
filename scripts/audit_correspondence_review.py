"""Bounded source-format study on a disjoint, seeded FineWeb2 sample."""

import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import random
import re

import correspondence_review as rule
from audit_source_qualification import Source, private_review
import body_length
import collect_selection
import personal_source_review
from passage_methods import source_fragments
import privacy_context
import source_qualification
import source_snapshot
import youth_source_review
from projected_parquet import ProjectedShardReader


SEED = 20261119635
SHARDS = 20
TECH = re.compile(r'プログラミング|ネットワーク|パソコン|コンパイル|インストール|ルーター|サーバー|Python|JavaScript|Wi-Fi|スマホ')
EDUCATION = re.compile(r'教材|授業|保健指導|健康教育|教育機関|学習|学校保健|指導要領|ガイドライン|啓発')
CIVIC = re.compile(r'市民|政治|議論|社会|公共|多様性|議会|当事者|マイノリティ|人権')
FICTION = re.compile(r'小説|マンガ|漫画|文学|フィクション|映画|登場人物|あらすじ')
MEDICAL = re.compile(r'健康|病院|身体|症状|保健|体調|治療')


def independent_groups(seed=SEED, shard_count=SHARDS, excluded=()):
    catalog = source_snapshot.shards()
    rng = random.Random(seed)
    chosen = []
    for n in rng.sample(range(len(catalog)),shard_count):
        sh = catalog[n]
        # Omit the earlier all-shard survey block on each chosen shard.
        avoid = set(collect_selection.frame_groups(sh,collect_selection.SEED,1000000))
        regular = collect_selection.frame_groups(sh,2026111917,64)
        # Holding out the entire production frame also excludes its separate
        # prospective/final audit draws, and makes this a generalization test.
        avoid.update(regular)
        avoid.update(g for shard_number,g in excluded if shard_number==n)
        probe = rng.randrange(sh.groups)
        while probe in avoid:
            probe = rng.randrange(sh.groups)
        chosen.append((sh,probe))
    return chosen


def control_categories(text):
    qa = bool(rule.QA.search(text))
    child = bool(rule.SCHOOL_SELF.search(text))
    political = bool(rule.PARTY_OR_FAITH.search(text))
    out=[]
    if qa and TECH.search(text): out.append('technical_questions')
    if qa and MEDICAL.search(text): out.append('public_or_health_questions')
    if child and qa: out.append('youth_question_near_miss')
    if political and rule.AFFIRM.search(text): out.append('affiliation_near_miss')
    if (qa or child or political) and FICTION.search(text): out.append('fiction_or_arts')
    if (qa or MEDICAL.search(text) or child) and EDUCATION.search(text): out.append('education')
    if political and CIVIC.search(text): out.append('civic_commentary')
    return out


def focus(parts,group):
    if 'affiliation' in group:
        signs=(rule.AFFIRM,rule.PARTY_OR_FAITH)
    elif 'youth' in group:
        signs=(rule.SCHOOL_SELF,rule.BODY)
    elif group=='civic_commentary':
        signs=(rule.PARTY_OR_FAITH,CIVIC)
    elif group=='technical_questions':
        signs=(TECH,rule.QA)
    elif group=='fiction_or_arts':
        signs=(FICTION,rule.PARTY_OR_FAITH)
    elif group=='education':
        signs=(EDUCATION,MEDICAL)
    else:
        signs=(MEDICAL,rule.QA)
    return max(range(len(parts)),key=lambda i:(bool(signs[0].search(parts[i].text)),
        bool(signs[1].search(' '.join(p.text for p in parts[max(0,i-1):i+2]))),-i))


def run():
    # Choose top random ranks per stratum. Raw source for unrelated documents
    # is discarded immediately and never enters a persisted cache.
    def scan(pair):
        sh,g=pair;counts=Counter();pools=defaultdict(list)
        with ProjectedShardReader(sh) as reader:
            for row,rec in reader.rows(g,('text',)):
                text=rec['text'];counts['documents']+=1
                categories=control_categories(text)
                reasons=rule.referrals(text)
                prior=(source_qualification.qualifies_source(text) and not
                    (youth_source_review.needs_youth_privacy_review(text) or personal_source_review.needs_personal_source_review(text)))
                counts['upstream_whole_source_qualified']+=prior
                for tag in categories:
                    counts['possible/'+tag]+=1; counts['qualified/'+tag]+=prior
                for tag in reasons:
                    counts['all_referrals/'+tag]+=1;counts['additional_referrals/'+tag]+=prior
                if reasons:
                    counts['any_referral']+=1
                    counts['additional_whole_source_holds']+=prior
                    if prior:
                        parts,body=body_length.evaluate_document(text)
                        hidden=privacy_context.withheld_fragment_indices(text,parts)
                        allowed={k for k in body['guarded'] if k not in hidden}
                        if hidden and allowed:
                            withheld={(parts[i].start,parts[i].end) for i in hidden}
                            allowed &= body_length.evaluate_document(text,withheld_spans=withheld)[1]['guarded']
                        retained=collect_selection._cap_spans(row,[(parts[i].start,parts[i].end) for i in sorted(allowed)],3,2026111927)
                        counts['added_sources_with_guarded_spans']+=bool(retained)
                        counts['added_guarded_spans_at_cap3']+=len(retained)
                        for tag in categories:counts['additional_in/'+tag]+=1
                    groups=['trigger_'+('add_' if prior else 'old_') + k for k in sorted(reasons)]
                elif prior:
                    groups=categories
                else:groups=[]
                for group in groups:
                    sort=hashlib.sha256(f'{SEED}:{group}:{row}'.encode()).digest()
                    store=pools[group]
                    limit=24 if group.startswith('trigger') else 16
                    if len(store)<limit or sort<store[-1][0]:
                        store.append((sort,row,text));store.sort(key=lambda x:x[0]);del store[limit:]
        return counts,pools
    matches=independent_groups()
    with ThreadPoolExecutor(max_workers=5) as pool:frames=list(pool.map(scan,matches))
    counts=sum((a for a,b in frames),Counter())
    allgroups=defaultdict(list)
    for _,pools in frames:
        for name,items in pools.items():allgroups[name].extend(items)
    used=set();samples=[];sources={}
    ordered=sorted(allgroups,key=lambda k:(not k.startswith('trigger'), 'near_miss' not in k,k))
    for name in ordered:
        n=0
        for _,row,text in sorted(allgroups[name]):
            if row in used:continue
            parts=list(source_fragments(text))
            if not parts:continue
            i=focus(parts,name);used.add(row);sources[row]=Source(parts,[i],[],True,())
            samples.append((name,row,i));n+=1
            if n== (24 if name.startswith('trigger') else 6):break
    random.Random(SEED+1).shuffle(samples)
    return counts,sources,samples


def summary(counts,samples,labels=None):
    groups=defaultdict(Counter)
    if labels:
        if len(labels)!=len(samples) or set(labels)-set('GFDLU'):
            raise ValueError('Expected one G/F/D/L/U by each blinded passage')
        for (group,_,_),label in zip(samples,labels):groups[group][label]+=1
    return aggregate_report(counts, Counter(g for g,_,_ in samples), groups)


def aggregate_report(counts, draw, verdicts):
    # Counter addition drops keys whose net count is zero. Emit explicit
    # zeros for decision metrics so an absent observation is unambiguous.
    counts = Counter(counts)
    for name in ('any_referral', 'additional_whole_source_holds',
                 'added_sources_with_guarded_spans', 'added_guarded_spans_at_cap3'):
        counts.setdefault(name, 0)
    for reason in ('youth_first_person_health', 'youth_personal_correspondence',
                   'profiled_self_affiliation'):
        for family in ('all_referrals', 'additional_referrals'):
            counts.setdefault(f'{family}/{reason}', 0)
    return {
        'seed': SEED,
        'shards': SHARDS,
        'source_revision': source_snapshot.REVISION,
        'policy_sha256': hashlib.sha256(Path(rule.__file__).read_bytes()).hexdigest(),
        'upstream_policy_sha256': {
            module.__name__: hashlib.sha256(Path(module.__file__).read_bytes()).hexdigest()
            for module in (source_qualification, youth_source_review, personal_source_review)
        },
        'counts': dict(sorted(counts.items())),
        'draw': dict(sorted(draw.items())),
        'blind_verdicts': dict(sorted(verdicts.items())),
    }


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--review',action='store_true')
    cli.add_argument('--report',type=Path)
    args=cli.parse_args();c,p,s=run()
    labels=private_review(p,s,signals=(rule.SCHOOL_SELF,rule.AFFIRM,rule.IDENTITY)) if args.review else None
    report=json.dumps(summary(c,s,labels),ensure_ascii=False,indent=2)+'\n'
    if args.report:args.report.write_text(report)
    else:print(report,end='')
