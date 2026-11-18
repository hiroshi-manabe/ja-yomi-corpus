"""Verify reviewed external literary passages at their original source coordinates."""

import argparse
import csv
import hashlib
import io
import json
import re
import urllib.request
import zipfile
from pathlib import Path

import hoshizora_selection
import verify_independent_fiction_option as hoshizora_cc_by
from selection_manifest import canonical, _publish


FORMAT = 'ja-yomi-aozora-selection-v1'
MIRROR = 'tknf/aozorabunko'
REVISION = 'e15e8593ab4a17ff97c42f6bd795f9c5ef4b0e5b'
CATALOG = 'index_pages/list_person_all_extended_utf8.zip'
CATALOG_HASH = 'e1862029f8673fe54f592e9142271ac431fddd99469dfea39a9062716983a6f7'
DEFAULT = Path(__file__).resolve().parents[1] / 'docs' / 'external-selection.json'
# The digest covers the exact work, approved spans, context, credits and review findings.
# A new span or new edition needs its own source review before being accepted.
REVIEWED = {
    '000090': 'be21cb5278c43f485f83081aa0e3bec2b0755ea95fd5192611d374ad9dfa9f9f',
    '003254': '4453df55c267904bd7a774fc5486aa49f384cb88145234e8bdfcea87d5b79d49',
}


def _sha(value):
    return hashlib.sha256(value).hexdigest()


def _download(path):
    with urllib.request.urlopen(f'https://raw.githubusercontent.com/{MIRROR}/{REVISION}/{path}', timeout=60) as response:
        return response.read(4_000_001)


def _member(fetch, path, expected, name, limit):
    packed = fetch(path)
    if _sha(packed) != expected:
        raise ValueError(f'Archive digest differs for {path}')
    with zipfile.ZipFile(io.BytesIO(packed)) as archive:
        if archive.namelist() != [name] or archive.getinfo(name).file_size > limit:
            raise ValueError(f'Unexpected ZIP member in {path}')
        return archive.read(name)


def _check_span(raw, source, span):
    start, end = span['start'], span['end']
    left, right = span['byte_start'], span['byte_end']
    if not (0 < start < end <= len(source) and 0 < left < right <= len(raw)):
        raise ValueError('Span outside original member')
    surface = source[start:end]
    # Strict decoding without newline translation or stripping any Aozora markup.
    if (raw[:left].decode('shift_jis') != source[:start]
            or raw[left:right].decode('shift_jis') != surface
            or hashlib.blake2b(surface.encode(), digest_size=16).hexdigest() != span['digest']):
        raise ValueError('Original byte or character coordinates disagree with the reviewed sentence')
    if (source[start - 1] not in '。\n　' or not surface.endswith('。')
            or re.search(r'[。！？\s｜《》［］※]', surface[:-1])):
        raise ValueError('Span is not one intact unmarked sentence')
    lo = source.rfind('\n', 0, start) + 1
    hi = source.find('\r\n', end)
    if hi < 0 or _sha(source[lo:hi].encode()) != span['paragraph_sha256']:
        raise ValueError('Surrounding paragraph differs from the reviewed passage')
    return surface


def _replay(data, fetch):
    records = {w['work_id']: w for w in data['works']}
    catalog = _member(fetch, CATALOG, CATALOG_HASH, 'list_person_all_extended_utf8.csv', 32_000_000)
    rows = csv.DictReader(io.TextIOWrapper(io.BytesIO(catalog), encoding='utf-8-sig', newline=''))
    found = set()
    resolved = []
    for row in rows:
        key = row['作品ID']
        if key not in records:
            continue
        work = records[key]
        path = f"cards/{work['author_id']}/files/{work['zip_name']}"
        if (key in found or row['人物ID'] != work['author_id']
                or row['テキストファイルURL'] != f'https://www.aozora.gr.jp/{path}'
                or any(row[field] != value for field, value in work['bibliography'].items())
                or row['作品著作権フラグ'] != 'なし' or row['人物著作権フラグ'] != 'なし'):
            raise ValueError('Unexpected rights, credit, edition or contributor in the pinned Aozora catalogue')
        raw = _member(fetch, path, work['zip_sha256'], work['member'], 2_000_000)
        if _sha(raw) != work['member_sha256']:
            raise ValueError('Whole-work digest has changed')
        original = raw.decode('shift_jis')
        for span in work['spans']:
            surface = _check_span(raw, original, span)
            resolved.append({'origin': 'aozora', 'work_id': key, 'source_url': row['テキストファイルURL'], 'start': span['start'],
                             'end': span['end'], 'digest': span['digest'], 'surface': surface})
        found.add(key)
    if found != set(records):
        raise ValueError('Work missing from pinned Aozora catalogue')
    return resolved


def _verify_aozora(data, *, replay=False):
    if (not isinstance(data, dict) or set(data) != {'format', 'mirror', 'revision', 'catalog', 'catalog_sha256', 'works'}
            or data['format'] != FORMAT or data['mirror'] != MIRROR or data['revision'] != REVISION
            or data['catalog'] != CATALOG or data['catalog_sha256'] != CATALOG_HASH
            or not isinstance(data['works'], list) or not data['works']):
        raise ValueError('Unrecognized external source snapshot')
    ids = set()
    count = 0
    for work in data['works']:
        key = work.get('work_id') if isinstance(work, dict) else None
        if not isinstance(key, str) or key in ids or _sha(canonical(work)) != REVIEWED.get(key):
            raise ValueError('Duplicate or unreviewed external source, edition or sentence')
        ids.add(key)
        count += len(work['spans'])
    if replay:
        _replay(data, _download)
    return {'sources': len(ids), 'sentences': count}


COMBINED = 'ja-yomi-external-selection-v2'
WITH_CC_BY = 'ja-yomi-external-selection-v4'
V4_COMPANION_SHA256 = '9c6bfa082188538cd5024f4448ea68cf894132f214d7000f57023147c4353b8c'


def _combined(data):
    return isinstance(data, dict) and data.get('format') in (COMBINED, WITH_CC_BY)


def verify(data, *, replay=False):
    """Check registered reviews offline. Replay also checks each complete original source."""
    if not _combined(data):
        return _verify_aozora(data, replay=replay)
    keys = {'format', 'aozora', 'hoshizora'}
    with_cc_by = data['format'] == WITH_CC_BY
    if with_cc_by:
        keys.add('hoshizora_cc_by')
    if (set(data) != keys or _sha(canonical(data['hoshizora'])) != hoshizora_selection.REVIEW_SHA256
            or (with_cc_by and _sha(canonical(data)) != V4_COMPANION_SHA256)):
        raise ValueError('Unreviewed external companion or Hoshizora selection')
    counts = _verify_aozora(data['aozora'], replay=replay)
    if replay:
        hoshizora_selection.resolve(data['hoshizora'])
        if with_cc_by:
            hoshizora_cc_by.resolve(data['hoshizora_cc_by'])
    extra = 2 if with_cc_by else 1
    return {'sources': counts['sources'] + extra, 'sentences': counts['sentences'] + extra}


def merge_aozora(data, addition):
    """Union approved work receipts from the same pinned catalogue without changing either input."""
    verify(data)
    _verify_aozora(addition)
    current = data['aozora'] if _combined(data) else data
    works = {w['work_id']: w for w in current['works'] + addition['works']}
    aozora = {**current, 'works': [works[key] for key in sorted(works)]}
    result = {**data, 'aozora': aozora} if _combined(data) else aozora
    verify(result)
    return result


def resolve(data):
    """Recover accepted surfaces for annotation after verifying their full source and context."""
    verify(data)
    if not _combined(data):
        return _replay(data, _download)
    rows = [*_replay(data['aozora'], _download), hoshizora_selection.resolve(data['hoshizora'])]
    if data['format'] == WITH_CC_BY:
        rows.append(hoshizora_cc_by.resolve(data['hoshizora_cc_by']))
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('manifest', type=Path, nargs='?', default=DEFAULT)
    parser.add_argument('--replay', action='store_true', help='Fetch and verify pinned public source and catalogue')
    parser.add_argument('--show', action='store_true', help='Replay and display accepted sentences for annotation')
    parser.add_argument('--check-publisher', action='store_true', help='Check the publisher EPUB and available independent chapter evidence')
    parser.add_argument('--add-aozora', type=Path, help='Merge a separately reviewed Aozora receipt from the same snapshot')
    parser.add_argument('--write-merged', type=Path, help='Write the combined receipt to a new path')
    args = parser.parse_args()
    data = json.loads(args.manifest.read_bytes())
    if args.write_merged and not args.add_aozora:
        parser.error('--write-merged needs --add-aozora')
    if args.add_aozora:
        data = merge_aozora(data, json.loads(args.add_aozora.read_bytes()))
    if args.check_publisher:
        verify(data)
        if not _combined(data):
            parser.error('--check-publisher needs the combined external manifest')
        hoshizora_selection.check_publisher(data['hoshizora'])
        if data['format'] == WITH_CC_BY:
            hoshizora_cc_by.check_publisher(data['hoshizora_cc_by'])
    result = verify(data, replay=args.replay and not args.show)
    rows = resolve(data) if args.show else []
    if args.write_merged:
        _publish(args.write_merged, (json.dumps(data, ensure_ascii=False, indent=2) + '\n').encode())
    if args.show:
        for row in rows:
            print(json.dumps(row, ensure_ascii=False))
        return
    print(json.dumps({**result, 'external_selection_sha256': _sha(canonical(data)), 'replayed': args.replay}))


if __name__ == '__main__':
    main()
