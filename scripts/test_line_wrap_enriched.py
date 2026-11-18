import hashlib
import unittest
from pathlib import Path
from unittest.mock import patch

import audit_final_selection as audit
import line_wrap_candidate as rule
import line_wrap_enriched_frame as frame
import line_wrap_validation_frame as first
import precision_preflight as pre
import source_snapshot as source
import validate_line_wrap_enriched as study


class EnrichedValidationTests(unittest.TestCase):
    def test_frozen_plan_excludes_supplements_and_previous_and_final_frames(self):
        plan = frame.load_plan()
        self.assertEqual(plan["groups_sha256"], "0d75cf6d321b79eb2c904cfc17bd45a846eb81e9c9f3f4f5bdc343d73539d23b")
        self.assertEqual((plan["groups_count"], plan["source_documents"]), (176, 176000))
        self.assertEqual(hashlib.sha256(Path(rule.__file__).read_bytes()).hexdigest(), frame.RULE)
        excluded = {(n, g.number) for n, g in first.geometry()}
        settings = {"frame_recipe": {"seed": 2026111917, "stride": 64}}
        for n, group, start, size in plan["groups"]:
            sh = source.shards()[n]
            self.assertNotIn((n, group), excluded)
            self.assertIn(group, audit.manifest.expected_frame(settings, sh))
            self.assertNotEqual(group, audit.frame_group(sh, settings, final=True)[0])
        reviewed = sorted(pre.checked_development_rows() | first.reserved_rows())
        import bisect
        for n, group, start, size in plan["groups"]:
            i = bisect.bisect_left(reviewed, start)
            self.assertTrue(i == len(reviewed) or reviewed[i] >= start + size)

    def test_actual_review_reservation_stays_in_this_frame_and_outside_final_rejections(self):
        data = frame.reserved_by_shard()
        self.assertEqual(sum(map(len, data.values())), 3424)
        settings = {"frame_recipe": {"seed": 2026111917, "stride": 64}}
        for n, g, start, size in frame.load_plan()["groups"]:
            if data[n].intersection(range(start, start + size)):
                self.assertNotEqual(g, audit.frame_group(source.shards()[n], settings, final=True)[0])

    def test_near_controls_are_visible_nonmatches_and_ignore_unrelated_paragraphs(self):
        self.assertEqual(study.arm("この荷物は", "届きました。", "\n"), "rule_positive")
        self.assertEqual(study.arm("入手するには", "資料を取り寄せます。", "\n"), "heading_or_label")
        self.assertEqual(study.arm("「帰ろう」", "そうしよう。", "\n"), "independent_turn")
        self.assertEqual(study.arm("この本を", "手に取った。", "\n"), "other_case_or_connective")
        self.assertIsNone(study.arm("この荷物は", "届きました。", "\n\n"))

    def test_document_uniqueness_and_even_selection_ignore_input_order(self):
        def make(row):
            return study.Case(row, 10, 1, (), None)
        groups = {(n, g): [make(n * 100 + g * 10 + i) for i in range(3)] for n in (0, 1) for g in (3, 4, 5)}
        caps = {"a": 5, "b": 5, "c": 12}
        pool = {label: groups for label in caps}
        result = study.choose(pool, caps)
        reverse = {label: {key: list(reversed(x)) for key, x in reversed(groups.items())} for label in caps}
        self.assertEqual(result, study.choose(reverse, caps))
        self.assertEqual([len(x) for x in result.values()], [5, 5, 8])
        self.assertEqual(len({key for key, item in result["a"]}), 5)
        self.assertEqual(len({key[0] for key, item in result["a"]}), 2)
        self.assertEqual(len({item.row for items in result.values() for key, item in items}), 18)

    def test_blocks_do_not_disclose_row_or_verdict_and_widen_if_anyone_refers_privacy(self):
        plan = {"groups_sha256": "a" * 64, "groups": [[0, 4, 100000, 1000], [0, 7, 110000, 1000]]}
        cases = {"a": [((0, 4), study.Case(100280, 10, 1, (), None)),
                       ((0, 7), study.Case(110200, 10, 1, (), None))]}
        with patch.object(frame, "load_plan", return_value=plan):
            res = study.reservation(cases, [{"a": ["independent_turn", "privacy"]}])
        self.assertEqual(res["blocks"], [[0, 4, [4]], [0, 7, None]])
        self.assertEqual(res["blocks_sha256"], pre.fingerprint(res["blocks"]))
        reserved = frame.decode_reservation(res, plan)[0]
        self.assertEqual(len(reserved), 1064)
        self.assertEqual(reserved, set(range(100256, 100320)) | set(range(110000, 111000)))
        corrupt = dict(res, blocks=[[0, 4, [16]]])
        corrupt["blocks_sha256"] = pre.fingerprint(corrupt["blocks"])
        with self.assertRaises(ValueError):
            frame.decode_reservation(corrupt, plan)


if __name__ == "__main__":
    unittest.main()
