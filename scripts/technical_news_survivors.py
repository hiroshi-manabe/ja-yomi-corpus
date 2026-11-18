"""Find retained alternatives for six reviewed technical and news losses in a fixed production frame."""
import argparse
import hashlib
import json
import re
import unicodedata
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from itertools import groupby
from pathlib import Path

import audit_final_selection as audit
import compare_precision_coverage as comparison
import coverage_final
import passage_methods
import precision_policy
import privacy_context
import refine_selection
import register_audit
import selection_manifest as manifest
import source_qualification
import source_snapshot as source
from projected_parquet import ProjectedShardReader


# Match a term inside the retained center, then require a corroborating subject cue
# within two sentences on either side. Counts describe search results, not judgments.
CUES = {
    'desktop_software': (r'タスクバー|デスクトップ|インストール|アンインストール|常駐ソフト|ドライバ|アイコン|Windows',
                         r'パソコン|コンピュータ|マウス|ソフト|Windows|ウィンドウズ|タスクバー|デスクトップ|レジストリ|OSの|アプリ'),
    'website_plugin': (r'プラグイン|アドオン|拡張機能|WordPress|ワードプレス',
                       r'WordPress|ワードプレス|テーマ|サイト|ブラウザ|ブログ|ウェブ|Web|ページ|Firefox|Chrome'),
    'web_extension': (r'プラグイン|アドオン|拡張機能',
                      r'WordPress|ワードプレス|テーマ|サイト|ブラウザ|ブログ|ウェブ|Web|ページ|Firefox|Chrome'),
    'computer_setup': (r'インストール|フォーマット|初期設定|無線LAN|Wi-?Fi|Raspberry\s*Pi|Raspbian|ラズパイ|Ubuntu|Linux|microSD',
                       r'パソコン|コンピュータ|Windows|Linux|Ubuntu|Raspberry\s*Pi|Raspbian|ラズパイ|ドライバ|ルータ|ネットワーク|OSの|OSを|SDカード|無線LAN'),
    'small_board_setup': (r'Raspberry\s*Pi|Raspbian|ラズ(?:ベリー)?パイ|NOOBS',
                          r'設定|インストール|起動|接続|フォーマット|SDカード|Linux|OS'),
    'japanese_input': (r'日本語入力|日本語(?:の)?入力|かな漢字変換|かな入力|ローマ字入力|入力メソッド|ATOK|(?<![A-Z])IME(?![A-Z])|Mozc|ことえり',
                       r'日本語|入力|キーボード|変換|IME|ATOK|Mozc|ことえり'),
    'monetary_policy': (r'日銀|日本銀行|金融政策|政策金利|中央銀行|FRB|FOMC|量的緩和|金融緩和|利上げ|利下げ',
                        r'市場|相場|為替|発表|見通し|予想|報道|報じ|観測|発言|予測|景気|決定|金融政策|金利'),
    'monetary_reporting': (r'日銀|日本銀行|金融政策|政策金利|中央銀行|FRB|FOMC|量的緩和|金融緩和|利上げ|利下げ',
                           r'報道|報じ|記者|声明|発表|会見|発言|観測|市場予想|市場の予想|織り込|見通し|予測|伝えた'),
    'political_analysis': (r'首相|総理|政権|官邸|幹事長|官房長官|内閣|野党|与党|自民党|民主党|国会|選挙',
                           r'政策|戦略|影響|発言|方針|姿勢|党内|支持|報道|メディア|記者|批判|背景|見方|政治'),
    'politics_and_media': (r'首相|総理|政権|官邸|幹事長|官房長官|内閣|野党|与党|自民党|民主党|国会|選挙|報道|記者|マスコミ|メディア',
                           r'報道|記者|マスコミ|メディア'),
}
COMPILED = {k:(re.compile(a,re.I),re.compile(b,re.I)) for k,(a,b) in CUES.items()}
POLITICS = re.compile(CUES['political_analysis'][0])
SEED = 'early-production-substitutes-20261119731'


def clean_parts(text, policy):
    if (policy.privacy_hold(text) or not source_qualification.qualifies_source(text)
            or refine_selection.final_source_hold(text)):
        return []
    parts = list(passage_methods.source_fragments(text))
    return [] if privacy_context.withheld_fragment_indices(text,parts) else parts


def norm(s):
    return unicodedata.normalize('NFKC',s)


def lost_sites(old, new, public, base_config):
    sites = set()
    n = 0
    _, old_policy = audit.policy(old)
    new_settings, new_policy = audit.policy(new)
    for number in (0,1):
        shard = source.shards()[number]
        group = comparison.group_number(shard,new_settings)
        if group in (audit.frame_group(shard,base_config,final=True)[0],
                     audit.frame_group(shard,base_config,prospective=True)[0]):
            raise ValueError('Study overlap')
        with (manifest.ShardManifest(old,shard,old_policy,readonly=True) as parent,
              manifest.ShardManifest(new,shard,new_policy,readonly=True) as child,
              ProjectedShardReader(shard) as reader):
            old_group, originals = audit.block(parent,group)
            new_group, kept = audit.block(child,group)
            if old_group != new_group or new_group != reader.groups[group] or not set(kept)<=set(originals):
                raise ValueError('Inconsistent saved blocks')
            retained = {e.row for e in kept}
            by_row = {r:list(es) for r,es in groupby(originals,key=lambda e:e.row) if r not in retained}
            for row,record in reader.rows(group,('text','url')):
                entries = by_row.get(row,())
                if any(rx.search(e.recover(record['text'])) for e in entries
                       for rx in (register_audit.TOPICS['technical'],register_audit.TOPICS['news'])):
                    if clean_parts(record['text'],public):
                        sites.add(coverage_final.site_hash(record['url']))
                        n += 1
    if n != 5 or None in sites:
        raise ValueError('Previously reviewed population differs')
    return sites


def group_plan(shard, settings):
    first = sorted(manifest.expected_frame(settings,shard))[:20]
    held = {audit.frame_group(shard,settings,final=True)[0], audit.frame_group(shard,settings,prospective=True)[0],
            audit.frame_group(shard,settings)[0], audit.register_group(shard)[0]}
    return [g for g in first if g not in held]


def read_shard(new,policy,settings,public,sites_to_omit,prior,shard):
    groups = group_plan(shard,settings)
    counts = Counter()
    hits = defaultdict(list)
    with (manifest.ShardManifest(new,shard,policy,readonly=True) as saved,
          ProjectedShardReader(shard) as reader):
        for group in groups:
            geo,items = audit.block(saved,group)
            if geo!=reader.groups[group]:
                raise ValueError('Source geometry changed')
            skip = prior|audit.precision_smoke_rows(shard,geo,settings,prior)
            by_row = {r:list(es) for r,es in groupby(items,key=lambda e:e.row) if r not in skip}
            counts['groups']+=1
            counts['source_rows']+=geo.rows
            for row,record in reader.rows(group,('text','url')):
                entries = by_row.get(row)
                if not entries:
                    continue
                site = coverage_final.site_hash(record['url'])
                if not site or site in sites_to_omit:
                    continue
                counts['retained_documents']+=1
                counts['retained_sentences']+=len(entries)
                text = record['text']
                probes = [(e,k) for e in entries for center in [norm(e.recover(text))]
                          for k,(rx,_) in COMPILED.items() if rx.search(center)]
                if not probes:
                    continue
                parts = clean_parts(text,public)
                if not parts:
                    continue
                index = {(p.start,p.end):i for i,p in enumerate(parts)}
                for e,k in probes:
                    i = index[e.start,e.end]
                    context = [p.text for p in parts[max(0,i-2):i+3]]
                    window = norm(' '.join(context))
                    if not COMPILED[k][1].search(window) or (k=='politics_and_media' and not POLITICS.search(window)):
                        continue
                    rank = hashlib.sha256(f'{SEED}:{k}:{row}:{e.start}'.encode()).hexdigest()
                    hits[k].append((rank,site,row,e.start,e.end,
                                    parts[i-1].text if i else '',parts[i].text,parts[i+1].text if i+1<len(parts) else ''))
    return counts,hits


def run(old,new,guarded,*,show=False):
    settings,policy = audit.policy(new)
    old_settings,old_policy = audit.policy(old)
    base,base_id = audit.policy(guarded)
    if (settings['base_policy']!=old_policy or old_settings['base_policy']!=base_id
            or settings['rules_sha256']!=precision_policy.rule_hashes()
            or old_settings['final_checks']!=refine_selection.final_recipe()):
        raise ValueError('Source policy changed')
    for module, field in ((source_qualification,'source_qualification_sha256'),
                          (privacy_context,'privacy_context_sha256')):
        if hashlib.sha256(Path(module.__file__).read_bytes()).hexdigest()!=old_settings[field]:
            raise ValueError('Source privacy screen changed')
    public = precision_policy.PrecisionPolicy(None)
    omit = lost_sites(old,new,public,base)
    prior = audit.bounded_tuning_rows()|audit.register_prior_exclusions()
    shards = source.shards()[:3]
    counts = Counter()
    all_hits = defaultdict(list)
    with ThreadPoolExecutor(max_workers=3) as pool:
        for total,hits in pool.map(lambda s:read_shard(new,policy,settings,public,omit,prior,s),shards):
            counts.update(total)
            for key,items in hits.items():
                all_hits[key].extend(items)
    results = {}
    reviewed = set()
    for topic in CUES:
        items = all_hits[topic]
        results[topic] = {'sentences':len(items),'documents':len({x[2] for x in items}),'sites':len({x[1] for x in items})}
        inspected_sites = set()
        for _,site,row,start,end,left,center,right in sorted(items):
            if site in inspected_sites:
                continue
            inspected_sites.add(site)
            reviewed.add((row,start,end))
            if show:
                print(topic,len(inspected_sites),json.dumps([left[:135],center[:235],right[:135]],ensure_ascii=False),flush=True)
            if len(inspected_sites)>=3:
                break
    return {'revision':source.REVISION,'policy':policy,'seed':SEED,'site_exclusions':len(omit),
            'shards':[s.number for s in shards], 'inspected_source_rows':sorted({row for row,_,_ in reviewed}),
            'inspected_occurrences':len(reviewed),
            'counts':dict(counts),'markers':results}


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('polished','precision','guarded','output'):
        parser.add_argument(name,type=Path)
    parser.add_argument('--show',action='store_true',help='Display short public context in this session')
    args = parser.parse_args()
    evidence = run(args.polished,args.precision,args.guarded,show=args.show)
    manifest._publish(args.output,manifest.canonical(evidence)+b'\n')
    print(json.dumps({k:v for k,v in evidence.items() if k!='inspected_source_rows'}))
