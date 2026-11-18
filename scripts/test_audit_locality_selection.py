import hashlib
import tempfile
import unittest
from contextlib import ExitStack, nullcontext
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import audit_final_selection as audit
import audit_locality_selection as locality
import locality_mask
import selection_manifest as manifest
import source_snapshot as source
import tutoring_reuse


class LocalityAuditTest(unittest.TestCase):
    def test_original_q5_membership_source_replay_final_membership_and_overlap_are_independent_checks(self):
        shard = source.Shard(0, 0, "test", 100, 1, 1, 8, "0" * 64)
        group = source.Group(0, 0, 1)
        text = "最初。次。末尾。"
        entries = [manifest.Entry.from_text(0, a, b, text) for a, b in [(0, 3), (3, 5), (5, 8)]]
        reasons = {(0, 3): "localized_introduction", (3, 5): "repeated_later_promotion"}
        receipt = {"localized_introduction": 1, "repeated_later_promotion": 1, "matched_occurrences": 2}
        proof = {"shard_summaries": [receipt]}
        mask = SimpleNamespace(receipt=receipt, nonempty_groups=lambda: (0,),
                               for_group=lambda group, original: frozenset((0, 1)))
        with (tempfile.TemporaryDirectory() as tmp, patch.object(source, "shards", return_value=[shard]),
              patch.object(locality_mask, "verify", return_value=proof),
              patch.object(locality_mask, "open_shard", side_effect=lambda *args, **kwargs: nullcontext(mask)),
              patch.object(audit, "load_spans", return_value={0: {"text": text, "url": "https://example.invalid"}}),
              patch.object(tutoring_reuse, "load_registry", return_value={}),
              patch.object(tutoring_reuse, "matched_spans", return_value=reasons) as match):
            original = Path(tmp) / "original"
            policy = manifest.initialize(original, {"version": 1})
            with manifest.ShardManifest(original, shard, policy) as saved:
                saved.write_group(group, entries, visited_rows=1)
            def final(name, kept):
                directory = Path(tmp) / name
                digest = manifest.initialize(directory, {"version": name})
                with manifest.ShardManifest(directory, shard, digest) as saved:
                    saved.write_group(group, kept, visited_rows=1)
                return directory
            out = final("actual", entries[2:])
            def check(final_dir, overlap=[1]):
                return locality.verified_omissions(tmp, original, policy, final_dir, proof, {entries[1]}, overlap)
            self.assertEqual(check(out), set(entries[:2]))
            with self.assertRaisesRegex(ValueError, "overlap"):
                check(out, [0])
            with self.assertRaisesRegex(ValueError, "assembled inventory"):
                check(final("erroneous", entries[1:]))
            match.return_value = {(0, 3): "localized_introduction"}
            with self.assertRaisesRegex(ValueError, "original locality evidence"):
                check(out)
            match.return_value = dict(reasons)
            match.return_value[(5, 8)] = "repeated_later_promotion"
            with self.assertRaisesRegex(ValueError, "original locality evidence"):
                check(out)

    def test_only_fresh_net_occurrences_get_verdicts_and_small_panels_are_exhaustive(self):
        def entry(row, start):
            return manifest.Entry(row, start, start + 1, b"A" * 16)
        a, b, c, d, e = entry(1, 0), entry(1, 2), entry(2, 0), entry(3, 0), entry(4, 0)
        with patch.object(tutoring_reuse, "reviewed_public_row", side_effect=lambda r: r == 1, create=True):
            items, result = locality.draw({a, b, c, d, e}, {a}, {1, 2}, 108)
            self.assertEqual(set(items), {d, e})
            self.assertEqual(result["gross_omitted"], 5)
            self.assertEqual(result["net_locality_omitted"], 4)
            self.assertEqual(result["prior_campaign_in_gross_occurrences"], 2)
            self.assertEqual(result["prior_campaign_in_boundary_overlap"], 1)
            self.assertEqual(result["known_prior_campaign_occurrences"], 1)
            self.assertEqual(result["other_prior_or_reserved_occurrences"], 1)
            self.assertEqual(result["drawn"], 2)
            self.assertTrue(result["exhaustive_fresh_panel"])
            empty, result = locality.draw({a, b, c}, {a}, {1, 2}, 108)
            self.assertEqual(empty, [])
            self.assertEqual(result["fresh_eligible_occurrences"], 0)
            self.assertEqual(result["drawn"], 0)
        self.assertEqual(audit.disposition(1, {1}, {1}, {1}, {1}, True, True), "line_wrap_excluded")
        self.assertEqual(audit.disposition(1, {1}, {1}, {1}, {1}, False, True), "locality_excluded")
        self.assertEqual(audit.disposition(1, {1}, {1}, {1}, set(), False, True), "precision_quality_excluded")
        self.assertEqual(audit.disposition(1, {1}, {1}, {1}, {1}), "identical_surface_omitted")

    def test_complete_audit_keeps_three_global_panels_blinded_and_excludes_discovery_documents(self):
        import assemble_selection
        import privacy_context
        import source_qualification

        with ExitStack() as stack:
            temp = Path(stack.enter_context(tempfile.TemporaryDirectory()))
            base, stage, precise, final = [temp / n for n in ("base", "stage", "precise", "final")]
            final.mkdir()
            (final / "assembly.json").write_text("{}")
            shard = source.Shard(0, 1, "synthetic", 100, 80, 1, 8, "a" * 64)
            geo = {0: source.Group(0, 1, 80)}
            boundary_proof, campaign_proof = {"excluded": 1}, {"matched_occurrences": 3}
            recipe = {"frame_recipe": {"fixture": 1}}
            parent = dict(recipe, base_policy="B", source_qualification_sha256=hashlib.sha256(
                    Path(source_qualification.__file__).read_bytes()).hexdigest(),
                    privacy_context_sha256=hashlib.sha256(Path(privacy_context.__file__).read_bytes()).hexdigest())
            output = dict(recipe, method="limit_identical_surfaces", base_policy="P", pre_cap_line_wrap=boundary_proof,
                          pre_cap_locality=campaign_proof, pre_cap_locality_overlap_by_shard=[1])
            settings = {base: (recipe, "B"), stage: (parent, "S"), final: (output, "F")}
            raw = {1: "一つ目です。", 2: "二つ目です。", 3: "この文字は\nここにあります。", 4: "街を歩いた。", 29: "雪が降った。"}
            records = {row: {"text": text, "url": "https://example.invalid"} for row, text in raw.items()}
            parts = {row: audit.evidence(record)[0][-1] for row, record in records.items()}
            spans = {r: manifest.Entry.from_text(r, part.start, part.end, raw[r]) for r, part in parts.items()}
            inv = {"policy_sha256": "F", "sentences": 1}
            def change(obj, key, **kwargs):
                return stack.enter_context(patch.object(obj, key, **kwargs))
            change(source, "shards", return_value=[shard])
            change(audit, "policy", side_effect=lambda path: settings[path])
            change(audit, "validate_precision_chain", return_value="P")
            change(audit, "frame_entries", return_value={})
            change(audit, "precision_replay", side_effect=lambda a,b,c,d,records,e: {r:(False,set()) for r in records})
            change(audit, "base_eligible", return_value={29:(set(),set())})
            change(audit.subprocess, "run", return_value=SimpleNamespace(stdout=b"[[29, []]]"))
            change(audit, "allowed_source", return_value=True)
            change(manifest, "_inventory", return_value={})
            change(audit, "verified_line_wrap_exclusions", return_value={spans[3]})
            change(assemble_selection, "verify_pre_cap_binding", return_value=None)
            change(locality, "verified_omissions", return_value={spans[1],spans[2],spans[3]})
            change(tutoring_reuse, "load_registry", return_value={})
            change(tutoring_reuse, "reserved_rows", return_value={1})
            change(tutoring_reuse, "reviewed_public_row", side_effect=lambda row: row==1)
            change(tutoring_reuse, "matched_spans", side_effect=lambda rec,_:{
                (parts[r].start,parts[r].end):"localized_introduction" for r in (1,2,3) if rec["text"]==raw[r]})
            change(audit, "prior_review_rows", return_value=set())
            stack.enter_context(patch('context_review_history.reserved_rows', return_value=frozenset()))
            stack.enter_context(patch('supplement_review_frames.reserved_rows', return_value=frozenset()))
            change(audit, "fresh_retained_frame", return_value=(inv, [spans[4]],
                {"total_occurrences": 1, "eligible_after_prior_review": 1, "excluded_by_prior_review": 0,
                 "drawn": 1, "draw_seed": audit.FINAL_DRAW_SEED + 11}))
            load = change(audit, "load_spans", side_effect=lambda rows: {r:records[r] for r in rows})
            state = audit.replay(base, temp, {29: records[29]}, geo, final=final, pre_cap=stage, stage_rules=temp,
                    model=temp, precision=precise, precision_rules=temp, line_wrap_masks=temp, locality_mask=temp)
            meta, chosen, _ = state
            self.assertEqual(chosen["line_wrap_excluded"], [(3, 1)])
            self.assertEqual(chosen["locality_excluded"], [(2, 0)])
            self.assertEqual(chosen["retained"], [(4, 0)])
            self.assertEqual(meta["global_retained_draw"]["eligible_after_prior_review"], 1)
            self.assertEqual(meta["global_locality_draw"]["known_prior_campaign_occurrences"], 1)
            self.assertEqual(meta["global_locality_draw"]["already_removed_by_boundary"], 1)
            self.assertEqual(meta["global_locality_draw"]["drawn"], 1)
            self.assertEqual(meta["global_line_wrap_draw"]["eligible_after_prior_review"], 1)
            load.assert_called_once_with({2,3,4})
            labels = {k: ["spam" if k == "locality_excluded" else "usable"] * len(v) for k,v in chosen.items()}
            report = audit.report(state, labels)
            audit.verify_report(state, report)
            self.assertEqual(report["panels"]["locality_excluded"]["verdict_counts"], {"spam": 1})

    def test_extra_prior_campaign_reservations_only_materialize_for_a_matching_final_frame(self):
        with (patch.object(audit, "bounded_tuning_rows", return_value={101}),
              patch.object(source, "shards", return_value=[source.Shard(0, 0, "test", 20, 10, 1, 8, "0"*64)]),
              patch.object(audit, "read_audit_shard", return_value=(0, "dummy", {})) as reader):
            audit.fetch_frame({}, final=True, additional_exclusions={102})
            self.assertEqual(reader.call_args.args[2], {101})
            self.assertEqual(reader.call_args.kwargs["additional_exclusions"], {102})
            with self.assertRaisesRegex(ValueError, "assembled"):
                audit.fetch_frame({}, prospective=True, additional_exclusions={102})


if __name__ == "__main__":
    unittest.main()
