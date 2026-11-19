"""Recover the historical 56-item, privacy-screened reviewed sample from pinned FineWeb2 byte ranges without rerunning selection."""

import argparse
import hashlib
import json
from pathlib import Path
import stat

import passage_methods
import precision_policy
import privacy_context
from projected_parquet import ProjectedShardReader
import selection_manifest as manifest
import source_snapshot as source

DOCS = Path(__file__).resolve().parents[1] / 'docs'
APPROVAL_SHA256 = 'f61517195e30bf79a1b64ed0375e9d2e845802ec2eabc690bf31209438ff3e34'
EXAMPLE_FIELDS = {'example_id', 'decision', 'stage', 'quality', 'sentence_id_sha256'}


class SampleReplayError(ValueError):
    pass


def fingerprint(obj):
    return hashlib.sha256(manifest.canonical(obj)).hexdigest()


def verify_approval(approval, expected):
    if fingerprint(approval) != expected:
        raise SampleReplayError('The supplied manifest differs from the checked-in review.')
    if approval['source_revision'] != source.REVISION:
        raise SampleReplayError('The source revision differs from the recorded review.')
    examples = approval['examples']
    if not examples or len(examples) != approval['safe_display_count']:
        raise SampleReplayError('The reviewed examples are suppressed or incomplete.')
    if any(set(e) != EXAMPLE_FIELDS or e['quality'] == 'privacy' for e in examples):
        raise SampleReplayError('An example lacks a public review.')
    if len({e['sentence_id_sha256'] for e in examples}) != len(examples):
        raise SampleReplayError('The review repeats an occurrence.')
    groups = approval['source_groups']
    if len(groups) != 12 or len({s for s, _ in groups}) != 12:
        raise SampleReplayError('Expected the twelve distinct source shards in the review.')


def matches_on_page(row, document, wanted):
    parts = list(passage_methods.source_fragments(document))
    matches = []
    for index, fragment in enumerate(parts):
        entry = manifest.Entry(row, fragment.start, fragment.end, manifest.text_digest(fragment.text))
        identity = hashlib.sha256(entry.sentence_id.encode('ascii')).hexdigest()
        if identity in wanted:
            if entry.recover(document) != fragment.text:
                raise SampleReplayError('An original sentence failed its source digest.')
            matches.append((index, identity))
    return parts, matches


def recover(approval, expected):
    verify_approval(approval, expected)
    import filter_sample_display as display

    receipts = {example['sentence_id_sha256']: example for example in approval['examples']}
    verified = {}
    downloaded = 0
    screen = precision_policy.PrecisionPolicy(None)
    catalog = source.shards()
    for shard, group in approval['source_groups']:
        with ProjectedShardReader(catalog[shard]) as reader:
            for row, record in reader.rows(group, columns=('text', 'url')):
                parts, matches = matches_on_page(row, record['text'], receipts)
                if not matches:
                    continue
                hidden = privacy_context.withheld_fragment_indices(record['text'], parts)
                if not display.page_is_displayable(record, hidden, screen):
                    raise SampleReplayError('A source is withheld by the review privacy checks.')
                for index, identity in matches:
                    if identity in verified or not display.window_is_displayable(parts, index):
                        raise SampleReplayError('A repeated or withheld context cannot be shown.')
                    previous, center, following = display.brief(parts, index)
                    verified[identity] = {
                        **receipts[identity], 'previous': previous, 'text': center, 'next': following,
                        'source_host': display.source_host(record['url']),
                    }
            downloaded += reader.source.bytes_received
    if verified.keys() != receipts.keys():
        raise SampleReplayError('A reviewed sentence was missing from the pinned groups.')
    examples = [verified[e['sentence_id_sha256']] for e in approval['examples']]
    if fingerprint(examples) != approval['examples_with_context_sha256']:
        raise SampleReplayError('Recovered text, context, host or review annotations differ.')
    return {**approval, 'examples': examples}, downloaded


def check_private_destination(path):
    try:
        mode = path.lstat().st_mode
    except FileNotFoundError:
        return
    if not stat.S_ISREG(mode) or stat.S_IMODE(mode) != 0o600:
        raise SampleReplayError('Use a new output path or an existing owner-only regular file.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest', type=Path, default=DOCS / 'representative-filter-sample.json')
    parser.add_argument('--output', type=Path, required=True, help='Owner-only local JSON with original text and context')
    parser.add_argument('--markdown', type=Path, help='Also write the verified examples as owner-only Markdown')
    args = parser.parse_args()
    paths = [args.output] + ([args.markdown] if args.markdown else [])
    if len({p.resolve() for p in [args.manifest, *paths]}) != len(paths) + 1:
        parser.error('Choose separate paths for the manifest and each output.')
    try:
        for p in paths:
            check_private_destination(p)
        approval = json.loads(args.manifest.read_bytes())
        payload, size = recover(approval, APPROVAL_SHA256)
        for p in paths:
            p.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            check_private_destination(p)
        manifest._publish(args.output, manifest.canonical(payload) + b'\n')
        if args.markdown:
            from filter_sample_markdown import write_markdown
            write_markdown(payload, args.markdown)
        print(f"Recovered {len(payload['examples'])} reviewed examples from 12 groups; "
              f"{size:,} verified source bytes downloaded.")
    except SampleReplayError as exc:
        parser.exit(1, f'{exc}\n')
    except (OSError, ValueError, KeyError, TypeError, IndexError, ImportError) as exc:
        parser.exit(1, f'Sample recovery failed ({type(exc).__name__}).\n')


if __name__ == '__main__':
    main()
