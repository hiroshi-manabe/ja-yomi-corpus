"""Audit Raspberry Pi setup evidence on pre-reserved public source rows from completed Q5 shards."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from itertools import groupby
import json
from pathlib import Path
import re
import unicodedata
from urllib.parse import unquote

import audit_final_selection as audit
import coverage_final
import line_wrap_enriched_frame as enriched
import line_wrap_validation_frame as first
import precision_policy
import raspberry_pi_review_reservation as reservation
import precision_preflight as pre
from projected_parquet import ProjectedShardReader
import selection_manifest as manifest
import source_snapshot as source
import technical_news_survivors as prior


DEVICE = re.compile(r"raspberry[\s._-]*pi|raspbian|\braspi(?:\b|[-_])|"
                    r"ラズ(?:ベリー?|ベリイ)?[ー・\s]*パイ|らず(?:べりー?)?ぱい",re.I)
SETUP = re.compile(r"設定|起動|接続|配線|導入|インストール|フォーマット|書き込|書き込む|書込|"
                   r"インストーラ|初期化|組み立|セットアップ|イメージ|書き出|SDカード|microSD|"
                   r"イーサネット|無線LAN|Wi-?Fi|Linux|Ubuntu|Raspbian|raspi-config|GPIO|SSH|NOOBS",re.I)


def normal(value):
    return unicodedata.normalize("NFKC",value)


URL_DEVICE = re.compile(r"raspberry[\s_.%/-]*pi|raspi(?:[-/_\d]|config|$)|raspbian|"
                        r"ラズ(?:ベリー?)?パイ|らずぱい|/rpi(?:[-/_\d]|$)", re.I)
URL_SEED = "setup-slug-202611191904"


def center_evidence(center, window):
    direct = bool(DEVICE.search(normal(center)))
    nearby = any(DEVICE.search(normal(f.text)) for f in window)
    action = bool(SETUP.search(normal(center)))
    return direct, nearby, action


def groups(shard, settings):
    public_rows = set(audit.reviewed_substitute_rows())
    public_rows.update(enriched.reserved_by_shard().get(shard.number, ()))
    for n, geo in first.geometry():
        if n == shard.number:
            public_rows.update(first.sampled_rows(n,geo))
    return public_rows, set(pre.selected_groups(shard,settings))


def check_shard(state, settings, policy, lost_sites, shard):
    available, pre_groups = groups(shard,settings)
    q5 = state/"candidate-05-precision/candidates"
    qa_group = audit.frame_group(shard,settings,final=True)[0]
    scanned = Counter()
    public = precision_policy.PrecisionPolicy(None)
    safe_sites = set()
    found = []
    with (manifest.ShardManifest(q5,shard,policy,readonly=True) as saved, ProjectedShardReader(shard) as reader):
        for number in sorted(manifest.expected_frame(settings,shard) - {qa_group}):
            geo = reader.groups[number]
            if number in pre_groups:
                available.update(pre.document_frame(shard.number,geo))
            selected = {r for r in available if geo.first_row <= r < geo.first_row + geo.rows}
            if not selected:
                continue
            _,entries = audit.block(saved,number)
            by_row = {r:list(items) for r,items in groupby(entries,key=lambda e:e.row) if r in selected}
            scanned["source_rows_in_frame"] += len(selected)
            if not by_row:
                continue
            scanned["groups_with_saved_rows"] += 1
            scanned["selected_documents"] += len(by_row)
            scanned["selected_occurrences"] += sum(map(len,by_row.values()))
            pages = {}
            for row,rec in reader.rows(number,("text",)):
                if row not in by_row:
                    continue
                t = rec["text"]
                if not DEVICE.search(normal(t)):
                    continue
                parts = prior.clean_parts(t,public)
                if not parts:
                    scanned["source_or_privacy_withheld_documents"] += 1
                    continue
                pages[row] = (t,parts)
            if not pages:
                continue
            for row,rec in reader.rows(number,("url",)):
                if row not in pages:
                    continue
                site = coverage_final.site_hash(rec["url"])
                if not site or site in lost_sites:
                    scanned["excluded_site_documents"] += 1
                    continue
                t,parts = pages[row]
                safe_sites.add(site)
                scanned["public_device_documents_other_sites"] += 1
                by_span={(p.start,p.end):i for i,p in enumerate(parts)}
                for e in by_row[row]:
                    center=e.recover(t)
                    i=by_span[e.start,e.end]
                    window=parts[max(0,i-2):i+3]
                    direct,neighbor,operates=center_evidence(center,window)
                    scanned["selected_centers_on_device_pages"]+=1
                    scanned["device_in_center"]+=direct
                    scanned["device_in_window"]+=neighbor
                    scanned["setup_cue_in_center"]+=operates
                    found.append((e.sentence_id,site,direct,neighbor,operates,[f.text for f in window],
                                  i-max(0,i-2)))
    return scanned,safe_sites,found


def url_shard(state, settings, policy, lost_sites, shard):
    q5 = state/"candidate-05-precision/candidates"
    existing, extra = groups(shard,settings)
    skipped = {audit.frame_group(shard,settings,**mode)[0] for mode in ({},{"final":True},{"prospective":True})}
    skipped.add(audit.register_group(shard)[0])
    ordered = sorted(manifest.expected_frame(settings,shard)-skipped,
                     key=lambda g: pre.fingerprint([URL_SEED,source.REVISION,shard.number,g]))[:16]
    counts, sites, nearby_sites, direct_sites = Counter(),set(),set(),set()
    measured_blocks=set()
    public=precision_policy.PrecisionPolicy(None)
    with (ProjectedShardReader(shard) as reader, manifest.ShardManifest(q5,shard,policy,readonly=True) as saved):
        for number in sorted(ordered):
            group, entries=audit.block(saved,number)
            by_row={r:list(items) for r,items in groupby(entries,key=lambda e:e.row)}
            counts.update(groups=1,source_rows=group.rows,selected_rows=len(by_row),selected_occurrences=len(entries))
            hits={}
            for row,rec in reader.rows(number,("url",)):
                if row in by_row and URL_DEVICE.search(normal(unquote(rec["url"]))):
                    site=coverage_final.site_hash(rec["url"])
                    if site and site not in lost_sites:
                        hits[row]=site
            if not hits:
                continue
            if number in extra:
                existing.update(pre.document_frame(shard.number,group))
            for row,rec in reader.rows(number,("text",)):
                if row not in hits:
                    continue
                text=rec["text"]
                parts=prior.clean_parts(text,public)
                if not parts:
                    continue
                site=hits[row]
                sites.add(site)
                counts["public_url_hit_docs"]+=1
                positions={(f.start,f.end):i for i,f in enumerate(parts)}
                for entry in by_row[row]:
                    center=entry.recover(text)
                    i=positions[entry.start,entry.end]
                    direct,near,act=center_evidence(center,parts[max(0,i-2):i+3])
                    counts["public_url_hit_occurrences"]+=1
                    counts["center_device"]+=direct
                    counts["setup_in_center_and_device_nearby"]+=near and act
                    counts["both_in_center"]+=direct and act
                    if direct and act:
                        direct_sites.add(site)
                        start = group.first_row + (row-group.first_row)//32*32
                        length = min(32,group.first_row+group.rows-start)
                        measured_blocks.add((shard.number,number,start,length,
                                             pre.fingerprint(["pi-study-row-v1",source.REVISION,row])))
                    if near and act:
                        nearby_sites.add(site)
                        counts["plausible_in_already_reserved_rows"]+=row in existing
    return counts,sites,nearby_sites,direct_sites,measured_blocks


def reserved_review(state, show=False):
    data = reservation.load()
    rows = reservation.reserved_rows()
    identified = [r for r in rows if pre.fingerprint(["pi-study-row-v1",source.REVISION,r])
                  == data["prior_reviewed_row_sha256"]]
    if len(identified) != 1:
        raise ValueError("Unable to resolve the checked public review row")
    row, = identified
    shard = source.shards()[data["shard"]]
    number = data["group"]
    q5 = state/"candidate-05-precision/candidates"
    settings,policy = audit.policy(q5)
    if (policy != data["precision"] or settings["rules_sha256"]!=precision_policy.rule_hashes()
            or number == audit.frame_group(shard,settings,final=True)[0]):
        raise ValueError("Unexpected policy or a sealed source group")
    public=precision_policy.PrecisionPolicy(None)
    lost = prior.lost_sites(state/"candidate-04-polished/candidates",q5,public,
                           audit.policy(state/"candidate-02/candidates")[0])
    count = 0
    with (ProjectedShardReader(shard) as reader, manifest.ShardManifest(q5,shard,policy,readonly=True) as saved):
        geo,entries = audit.block(saved,number)
        if (geo != reader.groups[number] or min(rows)<geo.first_row or max(rows)>=geo.first_row+geo.rows):
            raise ValueError("Reservation crosses its checked source group")
        selected=[e for e in entries if e.row==row]
        for r, rec in reader.rows(number,("text","url")):
            if r!=row:
                continue
            site=coverage_final.site_hash(rec["url"])
            if not site or site in lost or not URL_DEVICE.search(normal(unquote(rec["url"]))):
                raise ValueError("Expected an independent source matching the fixed URL screen")
            parts=prior.clean_parts(rec["text"],public)
            if not parts:
                raise ValueError("The registered source did not pass its full privacy checks")
            positions={(f.start,f.end):i for i,f in enumerate(parts)}
            kept_spans={(e.start,e.end) for e in selected}
            for ordinal,e in enumerate(selected,1):
                center=e.recover(rec["text"])
                i=positions[e.start,e.end];window=parts[max(0,i-2):i+3]
                direct,_,has_setup=center_evidence(center,window)
                count += direct and has_setup
                if show:
                    def neighbor(fragment):
                        return {"q5_selected":(fragment.start,fragment.end) in kept_spans,"text":fragment.text}
                    print("registered source center",ordinal,json.dumps({"double_cue":direct and has_setup,
                          "before":[neighbor(f) for f in parts[max(0,i-2):i]],"center":center,
                          "after":[neighbor(f) for f in parts[i+1:i+3]]},ensure_ascii=False),flush=True)
    if count != data["shortlisted_centers"]:
        raise ValueError("Actual selected centers differ from the pre-review reservation")
    return {"reservation_sha256":reservation.SHA256,"source":source.REVISION,"policy":policy,
            "public_sources":1,"source_rows_reserved":len(rows),"all_saved_on_page":len(selected),
            "double_cue_centers":count,"selected_centers_available_to_review":len(selected),"old_loss_sites_excluded":len(lost)}


def run(state, *, show=False, url_shortlist=False):
    if show and url_shortlist:
        raise ValueError("The wider URL search returns aggregate counts only")
    q5=state/"candidate-05-precision/candidates"
    q4=state/"candidate-04-polished/candidates"
    q2=state/"candidate-02/candidates"
    settings,policy=audit.policy(q5)
    if policy!=pre.PRECISION or settings["rules_sha256"]!=precision_policy.rule_hashes():
        raise ValueError("Unexpected precision inventory or source checks")
    omit=prior.lost_sites(q4,q5,precision_policy.PrecisionPolicy(None),audit.policy(q2)[0])
    shards=source.shards()[:12 if url_shortlist else 9]
    for sh in shards:
        if not (q5/"provenance"/f"{sh.number:03d}.json").is_file():
            raise ValueError("Incomplete precision shard")
    if url_shortlist:
        counts,sites,nearby,direct = Counter(),set(),set(),set()
        blocks = set()
        with ThreadPoolExecutor(max_workers=2) as pool:
            for total,s,n,d,b in pool.map(lambda sh:url_shard(state,settings,policy,omit,sh),shards):
                counts.update(total);sites.update(s);nearby.update(n);direct.update(d);blocks.update(b)
        saved=reservation.load()
        key=tuple(saved[name] for name in ("shard","group","first_reserved_row","reserved_rows","prior_reviewed_row_sha256"))
        if blocks!={key} or counts["both_in_center"]!=saved["shortlisted_centers"]:
            raise ValueError("The pinned search no longer reproduces its pre-review reservation")
        return {"revision":source.REVISION,"policy":policy,"shards":len(shards),"old_loss_sites_excluded":len(omit),
                "counts":dict(counts),"url_sites":len(sites),"center_action_plus_nearby_device_sites":len(nearby),
                "both_in_center_sites":len(direct),"url_seed":URL_SEED,"reviewed_occurrences":0}
    counts=Counter()
    sites=set()
    matches=[]
    with ThreadPoolExecutor(max_workers=2) as pool:
        for t,s,m in pool.map(lambda sh:check_shard(state,settings,policy,omit,sh),shards):
            counts.update(t);sites.update(s);matches.extend(m)
    if show:
        for i,(_,_,direct,near,act,window,center) in enumerate(sorted(matches)):
            print("context",i+1,{"device_in_center":direct,"device_in_window":near,"setup_cue_in_center":act},
                  json.dumps({"before":window[:center],"center":window[center],"after":window[center+1:]},ensure_ascii=False),flush=True)
    return {"revision":source.REVISION,"policy":policy,"shards":len(shards),"old_loss_sites_excluded":len(omit),
            "counts":dict(counts),"public_device_sites":len(sites),"public_centers_available_to_review":len(matches),
            "existing_reservations_only":True}


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("state",type=Path)
    parser.add_argument("--show",action="store_true")
    mode=parser.add_mutually_exclusive_group()
    mode.add_argument("--url-shortlist",action="store_true",help="Aggregate-only search of a separate broader URL frame")
    mode.add_argument("--review-registered",action="store_true",help="Recheck only the two centers in the checksum-bound new reservation")
    args=parser.parse_args()
    evidence = (reserved_review(args.state,show=args.show) if args.review_registered
                else run(args.state,show=args.show,url_shortlist=args.url_shortlist))
    print(json.dumps(evidence,indent=2,sort_keys=True))
