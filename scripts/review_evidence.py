"""Keep an explicitly made decision together with its text-free contextual and coverage reports."""

import argparse
import json
import re
from collections import Counter
from pathlib import Path

import archive_release
import audit_final_selection as audit
import selection_manifest as manifest


FILES = ('context-review.json', 'coverage.json', 'external-context-review.json')
MATCHED = 'matched-coverage.json'
FORMAT = 'ja-yomi-acceptance-evidence-v1'


def read(path):
    return json.loads(Path(path).read_bytes())


def check_prior_omissions(selection, settings, context):
    if "reviewed_omissions" in settings or "prior_reviewed_occurrence_omissions" in context:
        import audit_reviewed_omissions
        audit_reviewed_omissions.verify_portable(settings, read(selection/'assembly.json'), context)


def check_panels(panels):
    panel_fields = {'drawn', 'distinct_documents', 'whole_draw_sha256', 'verdict_counts', 'aggregate_only', 'receipts'}
    for panel in panels.values():
        if (set(panel) != panel_fields or not re.fullmatch(archive_release.HEX, panel['whole_draw_sha256'])
                or type(panel['drawn']) is not int or type(panel['distinct_documents']) is not int
                or not 0 <= panel['distinct_documents'] <= panel['drawn']):
            raise ValueError('Unexpected review panel fields or draw information')
        counts, receipts = panel['verdict_counts'], panel['receipts']
        if (not set(counts) <= audit.RATE_LABELS or any(type(n) is not int or n < 0 for n in counts.values())
                or sum(counts.values()) != panel['drawn']):
            raise ValueError('Invalid contextual review counts')
        if counts.get('privacy', 0):
            if panel['aggregate_only'] is not True or receipts:
                raise ValueError('A privacy panel must retain aggregate judgments only')
        elif (panel['aggregate_only'] is not False or len(receipts) != panel['drawn']
              or any(set(r) != {'verdict', 'sha256'} or not re.fullmatch(archive_release.HEX, r['sha256'])
                     for r in receipts)
              or Counter(r['verdict'] for r in receipts) != counts):
            raise ValueError('Visible review receipts disagree with verdict counts')


def pack(selection, decision, reports):
    """Return the existing decision with its source-free reports. Never infer acceptance."""
    settings = read(selection/'policy.json')
    policy = archive_release._id(settings)
    inventory = manifest._inventory(selection, policy, False)
    inventory_id = archive_release._id(inventory)
    if (decision.get('decision') != 'accept' or decision.get('policy_sha256') != policy
            or decision.get('inventory_sha256') != inventory_id or 'review_evidence' in decision
            or not all(decision.get(k) for k in ('retained_review', 'rejected_review', 'coverage_review', 'reviewers'))):
        raise ValueError('Supply the reviewer’s explicit decision and findings for the actual candidate')
    if set(reports) not in (set(FILES), set(FILES) | {MATCHED}):
        raise ValueError('Unexpected or missing review evidence')
    context, coverage, literary = (reports[k] for k in FILES)
    if (context.get('scope') != 'actual_complete_manifest' or context['policy_sha256'] != policy
            or context['inventory_sha256'] != inventory_id or context['total_fineweb2_retained'] != inventory['sentences']
            or context['external_stratum'] != audit.external_population(selection, settings, inventory)):
        raise ValueError('Contextual review is bound to a different final inventory')
    expected = {'retained', 'quality_excluded', 'document_cap_omitted', 'downstream_quality_excluded',
                'identical_surface_omitted'}
    if context.get('precision_policy_sha256'):
        expected.add('precision_quality_excluded')
    if not expected.issubset(context['panels']) or not context['audit_rule_hashes']:
        raise ValueError('Contextual review lacks its review pools or auditor identity')
    check_panels(context['panels'])
    check_prior_omissions(selection, settings, context)
    if 'global_retained_draw' in context:
        draw = context['global_retained_draw']
        counts = ('total_occurrences', 'eligible_after_prior_review', 'excluded_by_prior_review', 'drawn')
        if (any(type(draw.get(k)) is not int or draw[k] < 0 for k in counts)
                or draw['total_occurrences'] != inventory['sentences']
                or draw['eligible_after_prior_review'] + draw['excluded_by_prior_review'] != draw['total_occurrences']
                or draw['drawn'] != context['panels']['retained']['drawn']
                or draw['drawn'] > draw['eligible_after_prior_review']):
            raise ValueError('Fresh retained population differs from its inventory or reviewed panel')
        if 'supplement_sha256' in settings:
            approvals = audit.supplemental_approvals(selection, settings)
            if context.get('prior_supplement_review') != {
                    'supplement_sha256': settings['supplement_sha256'],
                    'distinct_documents': len({entry['row'] for entry in approvals})}:
                raise ValueError('Fresh review is missing the bound supplemental pages')
    if 'register_composition' in context:
        import register_composition
        register_composition.validate(context['register_composition'], context['panels'])
    for rule, draw, panel in (('pre_cap_line_wrap', 'global_line_wrap_draw', 'line_wrap_excluded'),
                              ('pre_cap_locality', 'global_locality_draw', 'locality_excluded')):
        if rule in settings and (context.get(draw, {}).get('proof_sha256') != archive_release._id(settings[rule])
                                 or panel not in context['panels']):
            raise ValueError('Review lacks the matching final pre-cap exclusion panel')
    if (coverage['scope'] != 'complete_selection' or coverage['policy'] != policy
            or coverage['source'] != inventory['revision'] or coverage['shards'] != len(inventory['shards'])
            or coverage['sentences_replayed'] != inventory['sentences']
            or coverage['ordered_logical_hashes_sha256'] != archive_release._id([s['logical_sha256'] for s in inventory['shards']])
            or coverage['assembled_coverage']['combined']['sentences_replayed'] != inventory['total_sentences']
            or coverage['assembled_coverage']['external']['selection_sha256'] != settings['external_selection_sha256']
            or coverage['assembled_coverage']['external']['sentences_replayed'] != inventory['external_sentences']
            or coverage['assembled_coverage']['external']['contributing_works'] != inventory['external_sources']):
        raise ValueError('Coverage report is bound to a different selection')
    if (literary['selection_sha256'] != settings['external_selection_sha256']
            or literary['totals']['sentences'] != inventory['external_sentences']
            or literary['totals']['works'] != inventory['external_sources']
            or len(literary['reviews']) != inventory['external_sentences']):
        raise ValueError('External review is bound to a different literary companion')
    if MATCHED in reports and (reports[MATCHED]['after_policy'] != context['precision_policy_sha256']
                               or reports[MATCHED]['before_policy'] != context['refinement_policy_sha256']):
        raise ValueError('Matched coverage uses different upstream policies')
    record = {**decision, 'review_evidence': {'format': FORMAT, 'reports': reports}}
    archive_release._validate_metadata(record)
    return record


def extract(selection, destination):
    """Recover original JSON values only after verifying the frozen decision and inventory."""
    policy = archive_release._id(read(selection/'policy.json'))
    manifest.verify(selection, policy)
    evidence = read(selection/'quality-review.json').get('review_evidence', {})
    reports = evidence.get('reports', {})
    if evidence.get('format') != FORMAT or set(reports) not in (set(FILES), set(FILES) | {MATCHED}):
        raise ValueError('This frozen review does not contain the portable report package')
    check_prior_omissions(selection, read(selection/'policy.json'), reports[FILES[0]])
    destination.mkdir(parents=True, exist_ok=True)
    for name, data in reports.items():
        manifest._publish(destination/name, manifest.canonical(data) + b'\n')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest='action', required=True)
    create = actions.add_parser('pack')
    create.add_argument('selection', type=Path)
    create.add_argument('decision', type=Path)
    create.add_argument('output', type=Path)
    for flag, name in (('--context-review', FILES[0]), ('--coverage', FILES[1]),
                       ('--external-review', FILES[2]), ('--matched-coverage', MATCHED)):
        create.add_argument(flag, dest=name, type=Path, required=name != MATCHED)
    recover = actions.add_parser('extract')
    recover.add_argument('selection', type=Path)
    recover.add_argument('destination', type=Path)
    args = parser.parse_args()
    if args.action == 'extract':
        extract(args.selection, args.destination)
        return
    reports = {name:read(path) for name, path in vars(args).items() if name in (*FILES, MATCHED) and path}
    decision = pack(args.selection, read(args.decision), reports)
    manifest._publish(args.output, manifest.canonical(decision) + b'\n')


if __name__ == '__main__':
    main()
