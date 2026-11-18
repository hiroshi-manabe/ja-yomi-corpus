"""Count an additional source hold on the two previously reviewed bounded frames."""

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path

from audit_source_qualification import DEVELOPMENT, INDEPENDENT, prepare
import personal_source_review
import source_qualification
from source_snapshot import REVISION, selected_rows


def run(seeds, fetch=None):
    if fetch is None:
        fetch = lambda rows: selected_rows(rows, columns=('text',))
    candidate = set()

    def mark(rows):
        locally_held = set()
        for row, rec in fetch(rows):
            if personal_source_review.needs_personal_source_review(rec['text']):
                locally_held.add(row)
            yield row, rec
        candidate.update(locally_held)

    sources = prepare(seeds, mark)
    counts = Counter()
    for row, page in sources.items():
        if not page.qualified:
            continue
        counts['eligible_sources'] += 1
        counts['eligible_spans'] += len(page.eligible)
        if row in candidate:
            counts['additional_holds'] += 1
            counts['additional_held_spans'] += len(page.eligible)
    return {
        'source_revision': REVISION, 'frame_seeds': list(seeds),
        'ancestor_qualification_sha256': hashlib.sha256(Path(source_qualification.__file__).read_bytes()).hexdigest(),
        'overlay_sha256': hashlib.sha256(Path(personal_source_review.__file__).read_bytes()).hexdigest(),
        'counts': counts,
    }


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('frame', choices=['earlier','independent'])
    args = cli.parse_args()
    print(json.dumps(run(DEVELOPMENT if args.frame == 'earlier' else INDEPENDENT), indent=2))
