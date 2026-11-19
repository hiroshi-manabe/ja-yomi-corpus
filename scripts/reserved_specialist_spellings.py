"""Count ten selected spellings on the original 6,912-row control frame, outside the discovery groups."""
import argparse
from collections import Counter, defaultdict
from functools import cached_property
import hashlib
import json
from pathlib import Path
import unicodedata

import audit_final_selection as audit
import compare_precision_coverage as matched
from collect_precision_nospin import disable_spinning
import explain_matched_precision_losses as discovery
import line_wrap_validation_frame as frame
import matched_specialist_spellings as specialist
import precision_policy
import privacy_screen
import refine_selection
import review_matched_precision_losses as review
import selection_manifest as manifest
import source_snapshot as source

WITNESS_TERMS = ('データベース監査', 'セル・ライブラリ', 'セルライブラリ', '地方交付税', '文字コード', '時代考証')


NARROW = ('データベース監査', 'セル・ライブラリ')


# Accepted in a separate targeted contextual review after the complete reserved-frame replay.
ACCEPTED = {
    'データベース監査': '04afe609ddcf434ceaecd33fb3ed38190ba287bd874e7d926d1d29bc30cdd05a',
    'セル・ライブラリ': 'd5263341123c7b327e5583db721d48e72b0cc03928aa05ef356c61224f874cdf',
}


def reviewed_positives(verified):
    if any(verified.get(term) != {key} for term,key in ACCEPTED.items()):
        raise ValueError("Accepted witness differs from the independently reviewed Q5 occurrence")
    return {'scope':'separate targeted contextual review of original Q5 centers and adjacent fragments',
            'algorithm':'SHA-256 of the ASCII FineWeb2 occurrence sentence_id',
            'confirmed_sentence_id_sha256':dict(ACCEPTED)}


class ProductionReplay:
    def __init__(self, state, q2, q4, q5):
        self.state = state
        self.settings = q5
        self.campaign_model = state / 'models/ruri-v3-30m'
        if refine_selection.recipe(q2, qualify=True, model_directory=self.campaign_model, final_checks=True) != q4:
            raise ValueError("Polished chooser or local model differs from production")
        self.counts = Counter()

    @cached_property
    def precision(self):
        path = self.state / 'models/rinna-gpt2-xsmall-int8'
        policy = precision_policy.load(self.settings, path)
        disable_spinning(policy.fluency_screen.model, path)
        return policy

    def check(self, record, guarded, polished, saved):
        q4 = refine_selection.choose(record, guarded, qualify=True, model_directory=self.campaign_model, final_checks=True)
        q5 = self.precision.choose(record, polished)
        for name, expected, observed in [('polished',polished,q4), ('precision',saved,q5)]:
            self.counts[name + '_replayed_source_rows'] += 1
            self.counts[name + '_whole_page_rejected'] += not observed
            self.counts[name + '_ordered_page_mismatches'] += observed != expected
            self.counts[name + '_saved_centers_missing_on_replay'] += len(set(expected)-set(observed))


def assess(state, *, view_terms=()):
    history, approved, base_settings = review.known_rows(state)
    q4, _ = audit.policy(state / 'candidate-04-polished/candidates')
    selected = state / 'candidate-05-precision/candidates'
    q5, policy = audit.policy(selected)
    prior = json.loads(discovery.REFERENCE.read_bytes())
    if (discovery.REFERENCE_DIGEST != review.digest(prior) or policy != prior['after_policy']
            or precision_policy.fingerprint(q4) != prior['before_policy'] or q5['rules_sha256'] != precision_policy.rule_hashes()):
        raise ValueError("Wrong production or discovery policy")
    privacy = precision_policy.PrecisionPolicy(None)
    guarded = state / 'candidate-02/candidates'
    polished = state / 'candidate-04-polished/candidates'
    rerun = ProductionReplay(state, base_settings, q4, q5)
    census = Counter()
    support = {term: discovery.Support() for term in specialist.TERMS}
    witnesses = defaultdict(dict)
    row_set = set()
    geometry = []
    for n, group in frame.geometry():
        shard = source.shards()[n]
        sampled = frame.sampled_rows(n,group)
        if not sampled <= history or row_set.intersection(sampled):
            raise ValueError("Control frame lost its reservation or repeats a source row")
        row_set.update(sampled)
        if n in prior['shards'] and group.number == matched.group_number(shard,q5):
            census['discovery_groups_excluded'] += 1
            continue
        if group.number == audit.frame_group(shard,base_settings,final=True)[0]:
            census['final_rejection_groups_excluded'] += 1
            continue
        allowed = sampled - approved
        census['approved_supplement_rows_excluded'] += len(sampled) - len(allowed)
        census['source_rows_after_exclusions'] += len(allowed)
        census['groups_after_exclusions'] += bool(allowed)
        geometry.append([n,group.number,sorted(allowed)])
        with manifest.ShardManifest(selected,shard,policy,readonly=True) as stored:
            actual, entries = audit.block(stored,group.number)
        if actual != group:
            raise ValueError("Retained block differs from the pre-existing reserved geometry")
        by_row = defaultdict(list)
        for entry in entries:
            if entry.row in allowed:
                by_row[entry.row].append(entry)
        census['groups_with_saved_centers'] += bool(by_row)
        group_cleared = False
        earlier = None
        with matched.ProjectedShardReader(shard) as reader:
            if reader.groups[group.number] != group:
                raise ValueError("Source geometry differs")
            visited = 0
            for row, record in reader.rows(group.number, columns=('text','url')):
                if row != group.first_row+visited:
                    raise ValueError("Source row missing")
                visited += 1
                original = by_row.pop(row, ())
                if not original:
                    continue
                census['rows_with_saved_centers'] += 1
                census['saved_centers'] += len(original)
                text = record['text']
                parts, hidden = audit.evidence(record)
                blocked = privacy_screen.private_spans(text)
                crosses = {(e.start,e.end) for e in original if any(e.start < hi and lo < e.end for lo,hi in blocked)}
                by_offset = {(p.start,p.end):i for i,p in enumerate(parts)}
                hidden_hits = set()
                for entry in original:
                    index = by_offset.get((entry.start,entry.end))
                    if index is None or parts[index].text != entry.recover(text):
                        raise ValueError("A selected occurrence did not align at its original surface")
                    if index in hidden:
                        hidden_hits.add((entry.start,entry.end))
                census['saved_centers_intersecting_raw_privacy_span'] += len(crosses)
                census['saved_centers_in_withheld_fragment'] += len(hidden_hits)
                census['saved_centers_intersecting_either'] += len(crosses | hidden_hits)
                blocked_page = not audit.allowed_source(text,q4) or bool(refine_selection.final_source_hold(text))
                privacy_page = privacy.privacy_hold(text)
                if blocked_page or privacy_page or blocked or hidden:
                    census['whole_source_withheld_rows'] += 1
                    census['whole_source_withheld_centers'] += len(original)
                    census['q4_source_qualification_or_final_source_hold_rows'] += blocked_page
                    census['q5_privacy_hold_rows'] += privacy_page
                    census['only_other_fragment_or_span_rows'] += not (blocked_page or privacy_page or crosses or hidden_hits)
                    census['only_other_fragment_or_span_centers'] += len(original) if not (blocked_page or privacy_page or crosses or hidden_hits) else 0
                    if earlier is None:
                        earlier = []
                        for directory, stage in ((guarded,q4['base_policy']), (polished,prior['before_policy'])):
                            with manifest.ShardManifest(directory,shard,stage,readonly=True) as db:
                                geo, items = audit.block(db,group.number)
                            if geo != group:
                                raise ValueError("Earlier production policy has different original source geometry")
                            by_page = defaultdict(list)
                            for item in items:
                                by_page[item.row].append(item)
                            earlier.append(by_page)
                    if not (set(original) <= set(earlier[1][row]) <= set(earlier[0][row])):
                        raise ValueError("Saved stages disagree on the held row")
                    rerun.check(record, earlier[0][row], earlier[1][row], original)
                    continue
                group_cleared = True
                census['qualified_source_rows'] += 1
                census['qualified_centers'] += len(original)
                tally = Counter()
                site = matched.site_hash(record['url'])
                for entry in original:
                    try:
                        surface = entry.recover(record['text'])
                    except ValueError:
                        raise ValueError("A selected occurrence did not verify") from None
                    i = by_offset.get((entry.start,entry.end))
                    if i is None or parts[i].text != surface:
                        raise ValueError("A selected occurrence is not an original fragment")
                    for term, pattern in specialist.PROBES.items():
                        if not pattern.search(surface):
                            continue
                        tally[term] += 1
                        if term not in WITNESS_TERMS or not site:
                            continue
                        window = tuple(p.text for p in parts[max(i-2,0):i+3])
                        if any(review.ADDRESS.search(v) or any(unicodedata.category(c)=='Cc' and c not in '\n\r\t'
                               for c in v) for v in window):
                            continue
                        key = review.digest([source.REVISION, 'reserved-specialist-v1',term,entry.sentence_id])
                        current = witnesses[term].get(site)
                        if current is None or key < current[0]:
                            # The aggregate path retains only an in-memory rank; actual contexts are opt-in.
                            context = (window, min(i,2)) if term in view_terms else None
                            stable_id = hashlib.sha256(entry.sentence_id.encode('ascii')).hexdigest()
                            witnesses[term][site] = (key,context,stable_id)
                for term,count in tally.items():
                    support[term].add(count,site)
            if visited != group.rows or by_row:
                raise ValueError("Incomplete source replay")
        census['groups_with_qualified_centers'] += group_cleared
    if len(row_set) != 6912 or len(frame.geometry()) != 27:
        raise ValueError("Original control frame changed")
    result = {'scope':'Q5 selected occurrences on the previously reserved control frame outside discovery and final groups',
        'source_revision':source.REVISION,'q5_policy':policy,'discovery_study_sha256':discovery.REFERENCE_DIGEST,
        'reserved_plan_sha256':hashlib.sha256(frame.PLAN.read_bytes()).hexdigest(),
        'approved_web_evidence_sha256':review.SUPPLEMENT_DIGEST,'final_history_sha256':review.HISTORY_DIGEST,
        'eligible_geometry_sha256':review.digest(geometry),'original_shards':len({n for n,_ in frame.geometry()}),
        'original_groups':len(frame.geometry()),'original_rows':len(row_set),'counts':{
            k:census[k] for k in ('discovery_groups_excluded','final_rejection_groups_excluded','approved_supplement_rows_excluded',
            'source_rows_after_exclusions','groups_after_exclusions','rows_with_saved_centers','groups_with_saved_centers',
            'saved_centers','whole_source_withheld_rows','whole_source_withheld_centers','qualified_source_rows',
            'qualified_centers','groups_with_qualified_centers')},
        'forms':{t:v.report() for t,v in support.items()},
        'privacy_crosscheck':{**dict(rerun.counts), **{k:census[k] for k in (
            'q4_source_qualification_or_final_source_hold_rows','q5_privacy_hold_rows',
            'only_other_fragment_or_span_rows','only_other_fragment_or_span_centers',
            'saved_centers_intersecting_raw_privacy_span','saved_centers_in_withheld_fragment','saved_centers_intersecting_either')}},
        'qualified_context_sites':{term:len(witnesses[term]) for term in WITNESS_TERMS}}
    result['reviewed_positives'] = reviewed_positives({
        term:{value[2] for value in witnesses[term].values()} for term in NARROW})
    samples = [(term, context, commitment) for term in dict.fromkeys(view_terms)
               for _, (_, context, commitment) in sorted(witnesses[term].items())]
    return result,samples


if __name__ == '__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('state',type=Path)
    out=cli.add_mutually_exclusive_group(required=True)
    out.add_argument('--output',type=Path)
    out.add_argument('--show',nargs='+',choices=WITNESS_TERMS,help='Transient context, at most one original center per term and coarse site')
    args=cli.parse_args()
    try:
        result,samples=assess(args.state,view_terms=args.show or ())
    except Exception as exc:
        raise SystemExit(f"Reserved spelling check failed ({type(exc).__name__})") from None
    if args.output:
        manifest._publish(args.output,(json.dumps(result,ensure_ascii=False,sort_keys=True,indent=2)+'\n').encode())
    else:
        for term,(window,i),_ in samples:
            print(json.dumps({'spelling':term, 'before':window[:i], 'center':window[i], 'after':window[i+1:]},ensure_ascii=False))
