import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import verify_katakana_survival as study


class KatakanaSiteProofTest(unittest.TestCase):
    def test_final_membership_counts_only_confirmed_sites_and_deduplicates_the_same_site(self):
        witnesses = [{'sentence_id_sha256': str(i) * 64, 'surface_blake2b128': str(i) * 32,
                      'site_hash': str(site) * 24} for i, site in [(1, 7), (2, 8), (3, 7)]]
        survey = {'witnesses_sha256': study.web.digest(witnesses), 'q5_policy': study.boundary.Q5,
                  'spelling': 'テスト', 'source_revision': study.source.REVISION}
        cfg = {'base_policy': study.boundary.Q5, 'method': 'limit_identical_surfaces', 'max_identical': 3,
               'reviewed_omissions_sha256': study.prior.EVIDENCE_SHA256}
        receipt = {'complete_shards': 3, 'policy_sha256': 'final', 'sentences': 17}
        inventory = {'sentences': 17}
        with (patch.object(study, 'SOURCE_STUDY_SHA', study.web.digest(survey)),
              patch.object(study.audit, 'policy', return_value=(cfg, 'final')),
              patch.object(study.predecessor, 'read', return_value=receipt),
              patch.object(study.source, 'shards', return_value=range(3)),
              patch.object(study.manifest, '_inventory', return_value=inventory),
              patch.object(study.released, 'find_observed', return_value={'1' * 64, '3' * 64})):
            result = study.final_membership(Path('selection'), survey, witnesses)
            self.assertEqual(result['actual_retained_witnesses'], 2)
            self.assertEqual(result['actual_distinct_witness_sites'], 1)
            self.assertEqual(result['assembled_inventory_sha256'], study.web.digest(inventory))
            with self.assertRaisesRegex(ValueError, 'witness list differs'):
                study.final_membership(Path('selection'), survey, witnesses[1:])

    def test_after_freeze_reuses_review_bound_inventory_and_still_checks_membership(self):
        witness = {'sentence_id_sha256': 'a' * 64, 'surface_blake2b128': 'b' * 32, 'site_hash': 'c' * 24}
        survey = {'witnesses_sha256': study.web.digest([witness]), 'q5_policy': study.boundary.Q5,
                  'spelling': 'テスト', 'source_revision': study.source.REVISION}
        policy = {'base_policy': study.boundary.Q5, 'method': 'limit_identical_surfaces', 'max_identical': 3,
                  'reviewed_omissions_sha256': study.prior.EVIDENCE_SHA256}
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            def write(name, obj):
                (path / name).write_text(json.dumps(obj))
            write('policy.json', policy)
            policy_hash = study.web.digest(policy)
            inventory = {'policy_sha256': policy_hash, 'sentences': 1, 'revision': study.source.REVISION}
            review = {'inventory_sha256': study.web.digest(inventory)}
            write('assembly.json', {'policy_sha256': policy_hash, 'sentences': 1, 'complete_shards': 1})
            write('freeze.json', {**inventory, 'review_sha256': study.web.digest(review)})
            write('quality-review.json', review)
            with (patch.object(study, 'SOURCE_STUDY_SHA', study.web.digest(survey)),
                  patch.object(study.source, 'shards', return_value=range(1)),
                  patch.object(study.manifest, '_inventory', side_effect=AssertionError('unnecessary second scan')),
                  patch.object(study.released, 'find_observed', return_value={witness['sentence_id_sha256']}) as find):
                result = study.final_membership(path, survey, [witness])
                self.assertEqual(result['actual_retained_witnesses'], 1)
                find.assert_called_once_with(path, inventory, [(witness['sentence_id_sha256'],)])
                write('quality-review.json', {})
                with self.assertRaisesRegex(ValueError, 'frozen inventory differs'):
                    study.final_membership(path, survey, [witness])

    def test_repeated_occurrence_with_different_claimed_domain_is_rejected(self):
        single = {'sentence_id_sha256': 'a' * 64, 'surface_blake2b128': 'b' * 32, 'site_hash': 'c' * 24}
        with self.assertRaisesRegex(ValueError, 'repeated witness'):
            study.entered([single, {**single, 'site_hash': 'd' * 24}])


if __name__ == '__main__':
    unittest.main()
