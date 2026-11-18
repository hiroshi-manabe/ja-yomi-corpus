import sqlite3
import unittest
from contextlib import nullcontext
from types import SimpleNamespace
from unittest.mock import patch

import audit_final_selection as audit
import precision_preflight as check
import source_snapshot as source


class ProductionPreflightTest(unittest.TestCase):
    settings = {"frame_recipe": {"seed": 2026111917, "stride": 64}}

    def test_complete_frame_is_deterministic_and_separate_from_reserved_groups(self):
        fixed = set()
        for shard in source.shards():
            selected = check.selected_groups(shard, self.settings)
            if shard.number >= check.SHARDS:
                self.assertEqual(selected, ())
                continue
            self.assertEqual(len(set(selected)), 2)
            reviewed = {audit.frame_group(shard, self.settings, **kw)[0] for kw in
                        ({}, {"final": True}, {"prospective": True})}
            reviewed.add(audit.register_group(shard)[0])
            self.assertTrue(reviewed.isdisjoint(selected))
            for number in selected:
                group = source.Group(number, shard.first_row + 1000 * number, 1000)
                fixed.update(check.document_frame(shard.number, group))
        prior = check.checked_development_rows()
        self.assertEqual(len(prior), 29442)
        self.assertTrue(fixed.isdisjoint(prior))
        self.assertEqual(len(fixed), 768)
        self.assertEqual(check.fingerprint(sorted(fixed)), "b874b733d547cfc396ef3b91250aa2cae15436ae9bdac58db7c9ac3d1e1f2db0")

    def test_final_global_registry_contains_every_document_of_this_frame(self):
        shard = source.shards()[0]
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.execute("CREATE TABLE groups (group_id INTEGER, first_row INTEGER, rows INTEGER)")
        db.executemany("INSERT INTO groups VALUES (?,?,?)", ((i, 1000 * i, 1000) for i in range(shard.groups)))
        with (patch.object(audit, "policy", return_value=({}, "fixture")),
              patch.object(source, "shards", return_value=(shard,)),
              patch.object(audit.manifest, "ShardManifest", return_value=nullcontext(SimpleNamespace(db=db)))):
            historical = audit.prior_review_rows(None, self.settings)
        from line_wrap_validation_frame import geometry, sampled_rows
        for number, reserved in geometry():
            if number == shard.number:
                self.assertTrue(sampled_rows(number, reserved) <= historical)
        for n in check.selected_groups(shard, self.settings):
            group = source.Group(n, n * 1000, 1000)
            eligible = check.document_frame(shard.number, group)
            self.assertTrue(eligible <= historical)
            self.assertTrue(set(range(group.first_row, group.first_row + group.rows)) - historical)

    def test_both_panels_publish_only_aggregates_even_without_a_private_verdict(self):
        fragment = SimpleNamespace(start=0, end=2, text="甲。")
        state = ({}, {"retained": [(1, 0)], "precision_omitted": [(2, 0)]},
                 {1: ([fragment], set()), 2: ([fragment], set())})
        result = check.aggregate(state, {"retained": ["usable"], "precision_omitted": ["privacy"]})
        check.verify_aggregate(state, result)
        for panel in result["panels"].values():
            self.assertEqual(set(panel), {"drawn", "distinct_documents", "whole_draw_sha256", "verdict_counts"})

        result["panels"]["retained"]["whole_draw_sha256"] = "changed"
        with self.assertRaises(ValueError):
            check.verify_aggregate(state, result)


if __name__ == "__main__":
    unittest.main()
