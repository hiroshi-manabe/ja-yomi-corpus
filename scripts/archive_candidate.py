"""Archive newly completed candidate shards to the project's private R2 bucket in a single pass."""

import argparse
import fcntl
import hashlib
import json
import re
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path

import archive_checkpoint
import selection_manifest as manifest
import source_snapshot as source
from collect_selection import frame_groups


BUCKET = 'ja-yomi-corpus'


def _checked_receipt(receipt, identity, prefix, file):
    name = file.name
    if receipt['identity'] != identity:
        raise ValueError(f'Archived identity differs for {name}')
    obj = receipt['object']
    digest = obj['sha256']
    if (not re.fullmatch('[a-f0-9]{64}', digest) or obj['bucket'] != BUCKET
            or obj['key'] != f'{prefix}/{digest}/{name}' or not isinstance(obj['bytes'], int) or obj['bytes'] <= 0):
        raise ValueError(f'Invalid verified object receipt for {name}')
    if name == 'policy.json' and (digest != archive_checkpoint.checksum(file) or obj['bytes'] != file.stat().st_size):
        raise ValueError('Archived policy checksum differs from its canonical contents')


def _store(file, receipts, identity, prefix, wrangler):
    receipt = {'identity': identity, 'object': archive_checkpoint.archive(
        file, bucket=BUCKET, prefix=prefix, wrangler=wrangler)}
    _checked_receipt(receipt, identity, prefix, file)
    manifest._publish(receipts / (file.name + '.receipt.json'), manifest.canonical(receipt) + b'\n')


def _already_stored(file, receipts, identity, prefix):
    path = receipts / (file.name + '.receipt.json')
    if not path.exists():
        return False
    _checked_receipt(json.loads(path.read_bytes()), identity, prefix, file)
    return True


def _group_count(path):
    # A selector may be creating the file or its schema during this pass.
    with closing(sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True, timeout=30)) as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='groups'").fetchone():
            return 0
        return db.execute('SELECT COUNT(*) FROM groups').fetchone()[0]


def _copy_spans(original, tmp, shard, policy, frame, expected):
    # Rebuild from the validated entries. The uploaded database then has only
    # the expected selection schema and bytes, even if the local DB has free pages.
    with manifest.ShardManifest(tmp, shard, policy) as clean:
        clean.db.execute('PRAGMA synchronous=OFF')  # Private temporary copy, fully checked before upload.
        for group, entries, _, disposition in original.blocks(with_disposition=True):
            if disposition == 'assessed':
                clean.write_group(group, entries, visited_rows=group.rows)
            else:
                clean.mark_outside_frame([group])
        if clean.summary(frame=frame) != expected:
            raise ValueError('Logical shard digest differs in the compact copy')
        return clean.path


def archive_completed(directory, *, limit=None, wrangler=None):
    """Store a verified receipt for each new complete shard. The source directory remains resumable."""
    if limit is not None and limit < 0:
        raise ValueError('The shard limit must be nonnegative')
    directory = Path(directory)
    settings = json.loads((directory / 'policy.json').read_bytes())
    policy_bytes = manifest.canonical(settings)
    policy = hashlib.sha256(policy_bytes).hexdigest()
    plan = settings['frame_recipe']
    if plan['revision'] != source.REVISION or plan['catalog_sha256'] != archive_checkpoint.checksum(source.CATALOG):
        raise ValueError('Candidate frame differs from the pinned source catalog')
    prefix = f'candidates/{policy}'
    receipts = directory / 'r2-archive' / policy
    receipts.mkdir(parents=True, exist_ok=True)
    stored = []
    with (receipts / 'lock').open('a') as lock, tempfile.TemporaryDirectory(prefix='ja-yomi-candidate-') as tmp:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        tmp = Path(tmp)
        policy_file = tmp / 'policy.json'
        policy_file.write_bytes(policy_bytes + b'\n')
        policy_id = {'policy_sha256': policy}
        policy_prefix = prefix + '/policy'
        policy_verified = _already_stored(policy_file, receipts, policy_id, policy_prefix)
        for shard in source.shards():
            if limit is not None and len(stored) >= limit:
                break
            original = manifest.ShardManifest(directory, shard, policy, readonly=True)
            if not original.path.exists() or _group_count(original.path) < shard.groups:
                continue
            with original:
                frame = set(frame_groups(shard, plan['seed'], plan['stride']))
                summary = original.summary(frame=frame)
                identity = {'policy_sha256': policy, 'shard': shard.number, 'logical_sha256': summary['logical_sha256']}
                shard_prefix = f"{prefix}/shard-{shard.number:03d}/{summary['logical_sha256']}"
                if not policy_verified:
                    _store(policy_file, receipts, policy_id, policy_prefix, wrangler)
                    policy_verified = True
                if _already_stored(original.path, receipts, identity, shard_prefix):
                    continue
                snapshot = _copy_spans(original, tmp, shard, policy, frame, summary)
            _store(snapshot, receipts, identity, shard_prefix, wrangler)
            snapshot.unlink()
            stored.append(shard.number)
    return {'bucket': BUCKET, 'policy_sha256': policy, 'new_shards': stored, 'receipts': str(receipts)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path, help='Completed or in-progress candidate directory')
    parser.add_argument('--limit', type=int, help='Maximum new shards to upload in this pass')
    parser.add_argument('--wrangler', help='Path to a Wrangler executable')
    args = parser.parse_args()
    print(json.dumps(archive_completed(args.directory, limit=args.limit, wrangler=args.wrangler)))


if __name__ == '__main__':
    main()
