"""Compare BCCWJ-guided thinning with size-matched random draws on 60 fixed precision groups."""
import argparse
from collections import Counter, defaultdict
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import random
from statistics import median

import assemble_selection as assembly
import audit_final_selection as audit
import compare_precision_coverage as matched
import coverage_final as coverage
import kana_balance
import kanji_pair_pilot
import line_wrap_mask
import locality_mask
from projected_parquet import ProjectedShardReader
import selection_manifest as manifest
import source_snapshot as source
import thinning_pilot as pilot
import tutoring_reuse


SHARDS = 60
CONTROLS = 20
CORE_SHA = "3e36a37557d62b5ff1d8d2b5a68dfc6da0b805139f0be6591d1153b38b2aca51"
OMISSIONS_SHA = "3efd9cb64be825171372023531c62a1b817fe768de1114af605a7f97295ba049"
EXAMPLES = (("商品", "紹介", "記事", "購入", "日本", "二十"), ("サイト", "サイズ", "サービス", "ページ", "メール", "ブログ"))
CUES = tuple(coverage.FORM_PROBES)
ROOT = Path(__file__).resolve().parents[1]


@dataclass
class Center:
    row: int
    site: str | None
    features: pilot.Fragment


def fingerprint(value):
    return hashlib.sha256(manifest.canonical(value)).hexdigest()


def references(path):
    if hashlib.sha256(path.read_bytes()).hexdigest() != CORE_SHA:
        raise ValueError("Expected the registered licensed BCCWJ core")
    han = kanji_pair_pilot.profile_core(path)
    kana = kana_balance.profile_core(path)["kana"]
    return (pilot.Profile(han.counts, han.positions, han.support),
            pilot.Profile(Counter(kana["counts"]), kana["total"], Counter(kana["docs"])))


def features(surface):
    counts = (Counter(), Counter())
    for form in coverage.forms(surface):
        if form.startswith("pair/"):
            counts[0][form[5:]] += 1
        elif form.startswith("katakana/"):
            counts[1][form[9:]] += 1
    labels = {name for name, regex in coverage.FORM_PROBES.items() if regex.search(surface)}
    return pilot.Fragment(counts, tuple(c.total() for c in counts), labels)


def read_groups(precision, masks):
    settings, policy = audit.policy(precision)
    reviewed = json.loads((ROOT/"docs/reviewed-malformed-omissions.json").read_bytes())
    if fingerprint(reviewed) != OMISSIONS_SHA or policy != line_wrap_mask.Q5:
        raise ValueError("Unexpected reviewed evidence or precision policy")
    omissions = assembly._reviewed_targets(reviewed, policy)
    rules = tutoring_reuse.load_registry()
    if locality_mask.software() != "fd734f6c9e28162d618e1d874fb13f44062d7a2245b5ccd07b01d4b1afe59bcf":
        raise ValueError("Unexpected locality matcher")
    result, receipts = [], []
    total = Counter()
    for shard in source.shards()[:SHARDS]:
        number = matched.group_number(shard, settings)
        with (manifest.ShardManifest(precision,shard,policy,readonly=True) as db,
              line_wrap_mask.open_shard(masks,precision,shard,policy) as boundary,
              ProjectedShardReader(shard) as reader):
            group, initial = audit.block(db,number)
            kept = set(boundary.for_group(group,initial))
            if reader.groups[number] != group:
                raise ValueError("Precision and source group geometry differ")
            remaining = defaultdict(list)
            for entry in initial:
                remaining[entry.row].append(entry)
            centers = []
            membership = hashlib.sha256()
            seen = 0
            group_counts = Counter(rows=0, precision=len(initial), boundary_excluded=len(initial)-len(kept),
                                   locality_gross=0, locality_net=0, reviewed_omissions=0)
            for row, record in reader.rows(number, columns=("text","url")):
                if row != group.first_row + seen:
                    raise ValueError("Missing or unordered row in matched group")
                seen += 1
                entries = remaining.pop(row, ())
                if not entries:
                    continue
                direct = tutoring_reuse.matched_spans(record, rules)
                site = coverage.site_hash(record["url"])
                for entry in entries:
                    surface = entry.recover(record["text"])
                    local = (entry.start,entry.end) in direct
                    group_counts["locality_gross"] += local
                    if entry not in kept:
                        continue
                    if local:
                        group_counts["locality_net"] += 1
                        continue
                    if entry.digest in omissions and hashlib.sha256(entry.sentence_id.encode("ascii")).hexdigest() in omissions[entry.digest]:
                        group_counts["reviewed_omissions"] += 1
                        continue
                    membership.update(assembly.PACK.pack(entry.digest,entry.row,entry.start,entry.end))
                    centers.append(Center(row,site,features(surface)))
            if remaining or seen != group.rows:
                raise ValueError("Incomplete matched source group")
            group_counts["rows"] = seen
            group_counts["eligible"] = len(centers)
            if len(centers) != len(initial)-group_counts["boundary_excluded"]-group_counts["locality_net"]-group_counts["reviewed_omissions"]:
                raise ValueError("Net selection mask counts differ")
            total.update(group_counts)
            receipts.append([shard.number,number,seen,membership.hexdigest(),boundary.receipt["root_sha256"]])
            result.append(centers)
        if len(result) % 10 == 0:
            print(f"Verified {len(result)} of {SHARDS} source groups",flush=True)
    if total["rows"] != SHARDS*1000:
        raise ValueError("Unexpected complete matched frame")
    return result, dict(total), fingerprint(receipts)


def profiles(centers):
    documents = defaultdict(list)
    for c in centers:
        documents[c.row].append(c.features)
    return [pilot.summarize(documents.values(),i) for i in range(2)]


def summary(values):
    return {"min":min(values), "median":median(values), "max":max(values)}


def draws(groups, refs):
    selected, uniform = [], [[] for _ in range(CONTROLS)]
    folds = []
    for parity in (0,1):
        train = [c for g in groups[1-parity::2] for c in g]
        training = profiles(train)
        burdens = [pilot.fit(p,r) for p,r in zip(training,refs,strict=True)]
        held, guided = [], []
        alternatives = [[] for _ in range(CONTROLS)]
        for n in range(parity,len(groups),2):
            group = groups[n]
            # The input and iteration order are bound to the original source offsets.
            rng = random.Random(f"precision-thinning:{pilot.DRAW_SEED}:{n}:guided")
            kept = [c for c in group if rng.random() < pilot.keep_probability(c.features,burdens)]
            held.extend(group)
            guided.extend(kept)
            for trial, control in enumerate(alternatives):
                rng = random.Random(f"precision-thinning:{pilot.DRAW_SEED}:{n}:uniform:{trial}")
                control.extend(rng.sample(group,len(kept)))
        if len({c.row for c in train} & {c.row for c in held}) or any(len(v) != len(guided) for v in alternatives):
            raise ValueError("Fold leakage or unequal control volume")
        def distance(cs):
            return [pilot.distance(p,r,sorted(b)) for p,r,b in zip(profiles(cs),refs,burdens,strict=True)]
        ctrl = [distance(cs) for cs in alternatives]
        folds.append({"held_shard_parity":parity,"training_centers":len(train),"held_centers":len(held),
                      "kept":len(guided),"fitted_vocabulary":[len(b) for b in burdens],"before_tv":distance(held),
                      "guided_tv":distance(guided),"uniform_tv":[summary(list(v)) for v in zip(*ctrl,strict=True)]})
        selected.extend(guided)
        for combined, arm in zip(uniform,alternatives,strict=True):
            combined.extend(arm)
    return selected, uniform, folds


def arm_stats(centers, refs, initial_sites=None):
    prof = profiles(centers)
    out = {"population/sentences":len(centers),"population/documents":len({c.row for c in centers}),
           "population/coarse_sites":len({c.site for c in centers if c.site}),
           "population/centers_without_site":sum(c.site is None for c in centers)}
    cue_docs, cue_sites = defaultdict(set), defaultdict(set)
    cue_mentions = Counter()
    for c in centers:
        for name in c.features.markers:
            cue_mentions[name] += 1
            cue_docs[name].add(c.row)
            if c.site:
                cue_sites[name].add(c.site)
    for name in CUES:
        out.update({f"cue/{name}/sentences":cue_mentions[name],f"cue/{name}/documents":len(cue_docs[name]),
                    f"cue/{name}/sites":len(cue_sites[name])})
    original_site_counts = []
    for i,(p,ref) in enumerate(zip(prof,refs,strict=True)):
        family = pilot.FAMILIES[i]
        vocab = {key for key,count in ref.documents.items() if count >= 5}
        out[f"{family}/positions"] = p.positions
        out[f"{family}/distinct_forms"] = len(p.counts)
        out[f"{family}/fixed_reference_tv"] = pilot.distance(p,ref,sorted(vocab))
        # Site support is exact across all 60 groups. The original bins include web-only forms.
        sites = defaultdict(set)
        for c in centers:
            if c.site:
                for key in c.features.counts[i]:
                    sites[key].add(c.site)
        original = {k:len(v) for k,v in sites.items()} if initial_sites is None else initial_sites[i]
        original_site_counts.append(original)
        breadth = Counter()
        for key, count in original.items():
            level = str(count) if count < 4 else "4plus"
            kinds = ["all"]
            if key in vocab:
                kinds.append("reference_5plus")
            elif not ref.documents[key]:
                kinds.append("absent_from_reference")
            now = len(sites.get(key, ()))
            for kind in kinds:
                prefix = f"{family}/original_sites_{level}/{kind}"
                breadth[prefix+"/forms_with_any_site"] += now > 0
                breadth[prefix+"/form_site_pairs"] += now
                breadth[prefix+"/forms_still_at_original_site_count"] += now == count
                if level == "4plus":
                    breadth[prefix+"/forms_still_at_four_or_more"] += now >= 4
        out.update(breadth)
        for key in EXAMPLES[i]:
            out[f"{family}/{key}/occurrences"] = p.counts[key]
            out[f"{family}/{key}/per_10000_positions"] = 10000*p.counts[key]/p.positions
    return out, original_site_counts


def assess(precision, masks, core):
    refs = references(core)
    groups, counts, commitment = read_groups(precision,masks)
    guided, controls, folds = draws(groups,refs)
    original = [c for g in groups for c in g]
    before,starting_sites = arm_stats(original,refs)
    after,_ = arm_stats(guided,refs,starting_sites)
    ctl = [arm_stats(x,refs,starting_sites)[0] for x in controls]
    metrics = {k:{"original":v,"guided":after[k],"equal_size_uniform":summary([s[k] for s in ctl])}
               for k,v in sorted(before.items())}
    reference_terms = {}
    for i,r in enumerate(refs):
        reference_terms[pilot.FAMILIES[i]] = {"weighted_positions":r.positions, "examples":{
            k:{"weighted_occurrences":r.counts[k],"per_10000_positions":10000*r.counts[k]/r.positions} for k in EXAMPLES[i]}}
    return {"source":source.REVISION,"precision_policy":line_wrap_mask.Q5,"reference_zip_sha256":CORE_SHA,
            "reviewed_omissions_sha256":OMISSIONS_SHA,"source_and_filtered_membership_sha256":commitment,
            "matched_group_seed":matched.SEED,"thinning_seed":pilot.DRAW_SEED,"source_counts":counts,"shards":SHARDS,
            "fold_assignment":"held-out even/odd shard numbers; training uses its complement",
            "control_draws":CONTROLS,"control_design":"uniform without replacement within each shard at its realized guided volume",
            "family_order":list(pilot.FAMILIES),"reference_terms":reference_terms,"folds":folds,"metrics":metrics}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("precision",type=Path)
    cli.add_argument("line_wrap_masks",type=Path)
    cli.add_argument("--bccwj-core",type=Path,required=True)
    cli.add_argument("--output",type=Path,required=True)
    args=cli.parse_args()
    report=assess(args.precision,args.line_wrap_masks,args.bccwj_core)
    manifest._publish(args.output,manifest.canonical(report)+b"\n")
