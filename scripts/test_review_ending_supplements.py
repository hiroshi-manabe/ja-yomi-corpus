import json
import unittest
from collections import Counter

import assemble_selection
import review_ending_supplements as study


class ReviewedEndingEvidenceTest(unittest.TestCase):
    def test_source_free_review_totals_and_pinned_integrity(self):
        path = study.DOCS/'reviewed-expressive-endings.json'
        data = json.loads(path.read_bytes())
        report = json.loads((study.DOCS/'reviewed-expressive-endings-audit.json').read_bytes())
        self.assertEqual(study.trial.spelling.pre.fingerprint(data),report['evidence_sha256'])
        length, vowel = study.FORMS
        counts = Counter(e['spoken_ending'] for e in data['entries'])
        self.assertEqual(counts,{length:12,vowel:7})
        self.assertEqual(len({e['source_site_sha256'] for e in data['entries']}),19)
        self.assertEqual(len({e['row'] for e in data['entries']}),19)
        old = [(study.DOCS/(name+'.json')) for name in study.ORIGINAL]
        for r in json.loads(old[-1].read_bytes())['entries']:
            self.assertFalse(any(e['spoken_ending']==r['spoken_ending'] and
                                 e['source_site_sha256']==r['source_site_sha256'] for e in data['entries']))
        earlier = assemble_selection.load_supplements(old)
        combined = assemble_selection.load_supplements([*old,path])
        self.assertEqual(len(combined['entries'])-len(earlier['entries']),19)
        self.assertEqual(sum(sum(g.values()) for g in report['review'].values()),38)
        self.assertEqual({f:s['accepted'] for f,s in report['review'].items()},counts)
