"""Measure recognized literary URLs in the declared production frame and in its saved selection."""
import argparse
import hashlib
import json
import os
import platform
import re
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from importlib.metadata import version
from pathlib import Path
from urllib.parse import urlsplit

import audit_final_selection as audit
import collect_selection
import search_fiction_chapters as fiction
import selection_manifest as manifest
import source_snapshot as source


Q5 = 'b65df807d14dd4d41db997a87cb410fc665e5edb2c5a5a7193391e0f76e654d6'


def digest(value):
    return hashlib.sha256(manifest.canonical(value)).hexdigest()


def load_json(path):
    return json.loads(path.read_bytes())


def production_chapter_kind(url):
    legacy = fiction.chapter_kind(url)
    if legacy:
        return legacy
    try:
        parsed = urlsplit(url)
        host = parsed.hostname
    except ValueError:
        return None
    if parsed.scheme not in ('http','https'):
        return None
    if host=='kakuyomu.jp' and re.fullmatch(r'/works/[0-9]+/episodes/[0-9]+/?',parsed.path):
        return 'kakuyomu-episode'
    if host=='slib.net' and re.fullmatch(r'/[0-9]+/?',parsed.path):
        return 'hoshizora-work'
    return None


def url_kinds(reader, group):
    seen = 0
    for row, record in reader.rows(group.number, columns=('url',)):
        if row != group.first_row + seen:
            raise ValueError('Pinned URL projection yielded missing or unordered rows')
        seen += 1
        url = record['url']
        kind = production_chapter_kind(url) if isinstance(url,str) else None
        if kind:
            yield row, kind
    if seen != group.rows:
        raise ValueError('Incomplete pinned URL projection')


def baseline_shard(shard, groups, *, opener=source.open_shard):
    groups = list(groups)
    if groups != sorted(set(groups)) or any(not 0 <= g < shard.groups for g in groups):
        raise ValueError('Expected ordered unique groups from the pinned shard')
    raw = Counter()
    hit_groups = []
    documents = 0
    with opener(shard,read_ahead=0) as reader:
        for number in groups:
            group = reader.groups[number]
            group_hits = Counter(kind for _, kind in url_kinds(reader,group))
            if group_hits:
                hit_groups.append(number)
                raw.update(group_hits)
            documents += group.rows
    return {'groups_scanned':len(groups), 'documents':documents,
            'hit_groups':hit_groups, 'raw_documents':dict(raw)}


def replay_shard(shard, base, selection, policy, *, opener=source.open_shard):
    """Reread only coarse hit groups, grouping approved occurrences by original source row."""
    groups = base['hit_groups']
    if groups != sorted(set(groups)) or any(not 0 <= g < shard.groups for g in groups):
        raise ValueError('Invalid matching-group list')
    raw, retained, sentences = Counter(), Counter(), Counter()
    if groups:
        with (opener(shard,read_ahead=0) as reader,
              manifest.ShardManifest(selection,shard,policy,readonly=True) as selected):
            for n in groups:
                geo, entries = audit.block(selected,n)
                if geo != reader.groups[n]:
                    raise ValueError('Saved selection geometry differs from the pinned source')
                multiplicity = Counter(e.row for e in entries)
                found = False
                for row, kind in url_kinds(reader,geo):
                    found = True
                    raw[kind] += 1
                    if count := multiplicity.get(row):
                        retained[kind] += 1
                        sentences[kind] += count
                if not found:
                    raise ValueError('Previously identified chapter group no longer has a matching URL')
    if dict(raw) != base['raw_documents']:
        raise ValueError('Source URL counts differ from the completed baseline')
    return {'groups_reopened':len(groups), 'raw_documents':dict(raw),
            'retained_documents':dict(retained), 'retained_sentences':dict(sentences)}


def frame_identity(path):
    config = load_json(path)
    if (digest(config)!=Q5 or config['method']!='precision_refinement'
            or config['source']!=source.REVISION or config.get('supplemental_groups')):
        raise ValueError('Expected the declared precision-stage frame policy')
    catalog = source.shards()
    count = sum(len(manifest.expected_frame(config,s)) for s in catalog)
    if count!=6349 or len(catalog)!=175:
        raise ValueError('Production frame does not cover the expected 6,349 groups')
    modules = [Path(__file__), Path(fiction.__file__), Path(source.__file__),
               Path(collect_selection.__file__), Path(manifest.__file__)]
    plan = {'format':'ja-yomi-chapter-framing-v2','dataset':source.DATASET,'revision':source.REVISION,
            'policy':Q5,'frame_recipe':config['frame_recipe'],'source_shards':len(catalog),
            'source_groups':count,'column':'url','python':platform.python_version(),
            'pyarrow':version('pyarrow'),'requests':version('requests'),
            'compiler_sha256':{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in modules}}
    return config,plan


def _checkpoint(path, identity, compute):
    if path.exists():
        receipt = load_json(path)
        if (set(receipt)!={'identity','data','sha256'} or receipt['identity']!=identity
                or digest([identity,receipt['data']])!=receipt['sha256']):
            raise ValueError('Chapter-study checkpoint does not match its inputs')
        return receipt['data']
    result = compute()
    receipt = {'identity':identity,'data':result,'sha256':digest([identity,result])}
    manifest._publish(path,manifest.canonical(receipt)+b'\n')
    return result


def run(frame, cache, *, selection=None, numbers=None, workers=3):
    config,plan = frame_identity(frame)
    plan_sha = digest(plan)
    root = cache / plan_sha
    root.mkdir(parents=True,exist_ok=True,mode=0o700)
    manifest._publish(root/'plan.json',manifest.canonical(plan)+b'\n')
    catalog = source.shards()
    if numbers is None:
        numbers = list(range(len(catalog)))
    if (not 1<=workers<=8 or not numbers or list(numbers)!=sorted(set(numbers))
            or not all(0<=n<len(catalog) for n in numbers)):
        raise ValueError('Use a nonempty ordered shard subset and between one and eight workers')
    selection_policy = None
    settings = None
    if selection is not None:
        settings = load_json(selection/'policy.json')
        selection_policy = digest(settings)
        if selection_policy!=Q5 and (settings.get('method')!='limit_identical_surfaces'
                or settings.get('base_policy')!=Q5 or settings.get('frame_recipe')!=config['frame_recipe']):
            raise ValueError('Expected the saved precision selection or the final assembly derived from it')
    baseline_dir = root/'baseline'
    baseline_dir.mkdir(exist_ok=True,mode=0o700)
    if selection is not None:
        replay_dir = root/'selection'/selection_policy
        replay_dir.mkdir(parents=True,exist_ok=True,mode=0o700)

    def check(number):
        shard = catalog[number]
        groups = sorted(manifest.expected_frame(config,shard))
        label = {'plan':plan_sha,'shard':number,'groups_sha256':digest(groups)}
        path = baseline_dir/f'{number:03d}.json'
        if selection is not None and not path.exists():
            raise ValueError('Complete the baseline for the requested shard before reconciling')
        base = _checkpoint(path,label,lambda:baseline_shard(shard,groups))
        if not set(base['hit_groups']).issubset(groups) or base['groups_scanned']!=len(groups):
            raise ValueError('Checkpoint exceeds the declared source frame')
        if selection is None:
            return base,None,None
        with manifest.ShardManifest(selection,shard,selection_policy,readonly=True) as part:
            summary = part.summary(frame=manifest.expected_frame(settings,shard))
        if selection_policy==Q5 and load_json(selection/'provenance'/f'{number:03d}.json')['refined']!=summary:
            raise ValueError('Completed precision-shard provenance disagrees with the inventory')
        binding = {**label,'baseline_sha256':digest(base),'selection_policy':selection_policy,
                   'logical_sha256':summary['logical_sha256']}
        result = _checkpoint(replay_dir/f'{number:03d}.json',binding,
                             lambda:replay_shard(shard,base,selection,selection_policy))
        return base,result,summary['logical_sha256']

    groups = documents = matched_groups = 0
    raw,retained,sentences = Counter(),Counter(),Counter()
    baseline_hashes, selected_hashes = [],[]
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for base,result,logical in pool.map(check,numbers):
            baseline_hashes.append(digest(base))
            groups += base['groups_scanned']
            documents += base['documents']
            matched_groups += len(base['hit_groups'])
            raw.update(base['raw_documents'])
            if result is not None:
                selected_hashes.append(logical)
                retained.update(result['retained_documents'])
                sentences.update(result['retained_sentences'])
    report = {'source_revision':source.REVISION,'plan_sha256':plan_sha,'frame_policy':Q5,
              'shards':list(numbers),'groups':groups,'source_documents':documents,
              'matching_groups':matched_groups,'matching_documents':dict(raw),
              'ordered_baseline_sha256':digest(baseline_hashes)}
    if selection is not None:
        report.update(selection_policy=selection_policy,ordered_shard_logical_sha256=digest(selected_hashes),
                      retained_documents=dict(retained),retained_sentences=dict(sentences),
                      scope='Within the original 6,349 production groups; independently added outside-frame groups and external works are separate.')
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('frame_policy',type=Path,help='Precision-stage policy.json')
    parser.add_argument('cache',type=Path,help='Private resumable aggregate directory')
    parser.add_argument('--selection',type=Path,help='Join a complete q5 shard or final capped selection to the saved baseline')
    parser.add_argument('--shards',help='Half-open shard range, e.g. 0:1; default all 175')
    parser.add_argument('--workers',type=int,default=3)
    parser.add_argument('--output',type=Path,required=True,help='Summary with aggregate counts')
    args=parser.parse_args()
    os.umask(0o077)
    numbers=collect_selection._shard_range(args.shards,len(source.shards())) if args.shards else None
    report=run(args.frame_policy,args.cache,selection=args.selection,numbers=numbers,workers=args.workers)
    args.output.parent.mkdir(parents=True,exist_ok=True)
    manifest._publish(args.output,manifest.canonical(report)+b'\n')
    print(json.dumps(report,sort_keys=True),flush=True)


if __name__=='__main__':
    main()
