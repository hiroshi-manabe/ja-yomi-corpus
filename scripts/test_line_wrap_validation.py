import hashlib
import unittest
from pathlib import Path

import audit_final_selection as audit
import line_wrap_candidate as candidate
import line_wrap_validation_frame as frame
import precision_preflight as pre
import source_snapshot as source
import validate_line_wrap as validation


class LineWrapValidationTest(unittest.TestCase):
    settings={'frame_recipe':{'seed':2026111917,'stride':64}}

    def test_rule_source_and_document_frame_are_pinned(self):
        self.assertEqual(hashlib.sha256(Path(candidate.__file__).read_bytes()).hexdigest(),validation.RULE)
        rows=frame.reserved_rows()
        self.assertEqual(len(rows),6912)
        self.assertEqual(pre.fingerprint(sorted(rows)),'70e6309128e5b1b0e03ee3d83b62a03bb094bd565ae6da6dd7e88b8b6f364d13')
        self.assertFalse(rows & pre.checked_development_rows())

    def test_every_group_is_in_production_and_separate_from_discovery_and_final(self):
        for n,g in frame.geometry():
            sh=source.shards()[n]
            exclude={audit.frame_group(sh,self.settings,**kw)[0] for kw in (
                {}, {'prospective':True},{'final':True})}
            exclude.update(pre.selected_groups(sh,self.settings))
            self.assertNotIn(g.number,exclude)
            self.assertIn(g.number,audit.manifest.expected_frame(self.settings,sh))

    def test_controls_are_separate_from_actual_matches_and_preserve_paragraphs(self):
        check=validation.stratum
        self.assertEqual(check('利用する人は','待っています。','\n'),'rule_positive')
        self.assertEqual(check('利用する人は','待っています。','\n\n'),'paragraph')
        self.assertIsNone(check('利用する人は','待っています。',' '))
        self.assertEqual(check('調べるには','一覧から選べます。','\n'),'heading_or_label')
        self.assertEqual(check('「いいね」','では、次に進みます。','\n'),'independent_turn')
        self.assertEqual(check('詳細を記載します。','順に説明します。','\n'),'paragraph')


if __name__=='__main__':
    unittest.main()
