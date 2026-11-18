"""Archive a compact project checkpoint in private R2 and verify the remote bytes."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess
import tempfile


def checksum(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def archive(path, *, bucket='ja-yomi-corpus', prefix='checkpoints', wrangler=None):
    """Return a content-addressed object receipt; SQLite sources use a consistent snapshot."""
    if not re.fullmatch(r'[a-z0-9][a-z0-9/-]*', prefix) or '..' in prefix:
        raise ValueError('Invalid checkpoint prefix')
    path = Path(path)
    if path.suffix not in ('.json', '.sqlite', '.db', '.gz'):
        raise ValueError('Expected a selection checkpoint, manifest or aggregate report')
    command = [wrangler] if wrangler else ([shutil.which('wrangler')] if shutil.which('wrangler')
                                          else ['npx', '--offline', 'wrangler'])
    with tempfile.TemporaryDirectory(prefix='ja-yomi-checkpoint-') as tmp:
        snapshot = Path(tmp) / path.name
        if path.suffix in ('.db', '.sqlite'):
            src = sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True, timeout=60)
            dst = sqlite3.connect(snapshot)
            try:
                src.backup(dst)
            finally:
                dst.close()
                src.close()
        else:
            shutil.copyfile(path, snapshot)
        digest = checksum(snapshot)
        object_path = f'{bucket}/{prefix}/{digest}/{path.name}'
        subprocess.run([*command,'r2','object','put',object_path,'--file',str(snapshot),'--remote'], check=True)
        recovered = Path(tmp) / 'remote-copy'
        subprocess.run([*command,'r2','object','get',object_path,'--file',str(recovered),'--remote'], check=True)
        if checksum(recovered) != digest:
            raise IOError('R2 read-back differs from the checkpoint snapshot')
        return {'bucket':bucket, 'key':object_path.split('/',1)[1], 'sha256':digest,
                'bytes':snapshot.stat().st_size}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('file',type=Path)
    parser.add_argument('--prefix',default='checkpoints')
    parser.add_argument('--wrangler',help='Path to a Wrangler executable')
    args=parser.parse_args()
    print(json.dumps(archive(args.file,prefix=args.prefix,wrangler=args.wrangler)))


if __name__=='__main__':
    main()
