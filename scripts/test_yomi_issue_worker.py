"""Check that the review worker closes issues only after Pages confirms publication."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

import run_yomi_issue_worker as worker
from yomi_api_cache import json_bytes


class IssueWorkerTests(unittest.TestCase):
    def plan_changed_document(self, old_rows, new_rows, operations, *, state="detail", **extra):
        old = dict(number=7, state=state, revision="old", sentences=old_rows)
        new = dict(old, revision="new", sentences=new_rows)
        index = dict(documents=[dict(number=7, revision="new", state=state)])
        payload = dict(format="ja-yomi-review-issue-v1", revisions={"7": "old"}, operations=operations, **extra)
        with (patch.object(worker, "document_at_revision", return_value=old),
              patch.object(worker, "load", return_value=new)):
            return worker.plan_review(Path("."), "main", index, payload)

    def test_detail_approval_survives_background_registration_in_context(self):
        # Issue #76 approved 6つ子 while an unrelated badge was rejected and two were registered.
        target = dict(number=31499, text="6つ子で", status="draft", detail=[dict(span=[0, 3])])
        rejected = dict(number=31495, text="にいてんごむっ", status="draft")
        approved = dict(number=31503, text="兄松弟松", status="draft")
        badges = [dict(kind="registered", span=[i, i + 2]) for i in (0, 2)]
        old = [dict(rejected, dictionary=[dict(kind="registered", span=[0, 7], pending_registration="pending")]),
               target, dict(approved, dictionary=[dict(b, pending_registration="pending") for b in badges])]
        new = [rejected, target, dict(approved, dictionary=badges)]
        approval = [dict(op="approve_details", doc=7)]
        effective, applied, returned, _, _ = self.plan_changed_document(old, new, approval)
        self.assertEqual((applied, returned), ([7], []))
        self.assertEqual(effective["revisions"], {"7": "new"})
        self.assertEqual(effective["operations"], approval)
        for updated, operations, extra in [
            ([rejected, dict(target, detail=[dict(span=[0, 2])]), new[2]], approval, {}),
            ([dict(rejected, units=[]), target, new[2]], approval, {}),
            (new, approval, dict(dictionary_review=dict(disabled=[]))),
            (new, [dict(op="approve_bulk", doc=7)], dict(state="bulk")),
        ]:
            with self.subTest(updated=updated, operations=operations, extra=extra):
                plan = self.plan_changed_document(old, updated, operations, **extra)
                self.assertIsNone(plan[0])
                self.assertIn("dictionary candidates changed", plan[2][0]["reason"])

    def test_detail_badge_on_same_sentence_must_be_disjoint_from_every_target(self):
        row = dict(number=9, text="甲乙丙丁", status="draft", detail=[dict(span=[0, 1]), dict(span=[2, 4])])
        approval = dict(op="approve_details", doc=7)
        edit = dict(op="replace_range", doc=7, sentence=9, span=[0, 1], units=[dict(surface="甲", reading="コウ")])

        def plan(badge, *edits):
            return self.plan_changed_document([dict(row, dictionary=[badge])], [row], [*edits, approval])

        outside = dict(kind="registered", span=[1, 2])
        self.assertEqual(plan(outside)[1], [7])
        self.assertEqual(plan(outside, edit)[0]["operations"], [edit, approval])
        for badge in [dict(span=[0, 1]), dict(span=[1, 3]), dict(kind="registered")]:
            self.assertIsNone(plan(badge)[0])
        comment = dict(op="review_comment", doc=7, sentence=9, comment="確認")
        self.assertEqual(plan(outside, comment)[0]["operations"], [comment, approval])
        self.assertIsNone(plan(dict(span=[0, 1]), comment)[0])
        self.assertIsNone(plan(outside, dict(op="skip", doc=7, sentence=9))[0])
        self.assertIsNone(plan(outside, dict(edit, span=[1, 2]))[0])

    def test_bulk_approval_returns_when_a_linked_b_occurrence_changes(self):
        payload = dict(format="ja-yomi-review-issue-v1", revisions={"7": "old"},
                       operations=[dict(op="approve_bulk", doc=7)])
        unit = dict(start=0, end=2, surface="県下", reading="ケンカ", provisional_b=True)
        row = dict(number=9, text="県下", status="draft", units=[unit])
        old = dict(number=7, state="bulk", revision="old", sentences=[row])
        new = dict(old, revision="new", sentences=[dict(row, units=[dict(unit, provisional_b=False)])])
        index = dict(documents=[dict(number=7, revision="new", state="bulk")])
        with (patch.object(worker, "document_at_revision", return_value=old),
              patch.object(worker, "load", return_value=new)):
            effective, _, returned, _, _ = worker.plan_review(Path("."), "main", index, payload)
        self.assertIsNone(effective)
        self.assertEqual(returned[0]["replay"], [])

    def test_does_not_carry_bulk_approval_onto_an_unseen_provisional_b_review(self):
        approval = dict(op="approve_bulk", doc=7)
        payload = dict(format="ja-yomi-review-issue-v1", revisions={"7": "old"}, operations=[approval])
        unit = dict(start=0, end=2, surface="県下", reading="ケンカ")
        row = dict(number=9, text="県下", status="draft", units=[unit])
        old = dict(number=7, state="bulk", revision="old", sentences=[row])
        option = dict(kind="provisional_b", units=[dict(surface="県", reading="ケン"), dict(surface="下", reading="カ")])
        new = dict(old, revision="new", sentences=[dict(row, units=[dict(unit, split_suggestions=[option])])])
        index = dict(documents=[dict(number=7, revision="new", state="bulk")])
        with (patch.object(worker, "document_at_revision", return_value=old),
              patch.object(worker, "load", return_value=new)):
            effective, applied, returned, _, _ = worker.plan_review(Path("."), "main", index, payload)
        self.assertIsNone(effective)
        self.assertEqual(applied, [])
        self.assertIn("provisional B review changed", returned[0]["reason"])
        self.assertEqual(returned[0]["replay"], [])

    def test_issue_receipt_can_close_before_dictionary_result_is_published(self):
        issue = dict(number=42, submission="submission")
        dictionary = dict(issue, kind="dictionary")
        index = dict(submission_receipts={"submission": dict(status="applied", issue=42)},
                     dictionary_pending=[dict(submission="submission", issue=42)])
        self.assertTrue(worker.published_job(index, issue))
        self.assertFalse(worker.published_job(index, dictionary))
        index["dictionary_pending"].clear()
        self.assertTrue(worker.published_job(index, dictionary))

    def test_partial_review_keeps_other_documents_and_reports_replayable_operations(self):
        approval = dict(op="approve_bulk", doc=7)
        reading = dict(op="reading", doc=7, sentence=9)
        safe_edit = dict(op="reading", doc=7, sentence=10)
        unaffected = dict(op="approve_bulk", doc=8)
        payload = dict(format="ja-yomi-review-issue-v1", revisions={"7": "old", "8": "stable"},
                       operations=[approval, reading, safe_edit, unaffected])
        row = dict(number=9, text="原文", status="draft")
        sibling = dict(number=10, text="そのまま", status="draft")
        old = dict(number=7, revision="old", state="bulk", sentences=[row, sibling])
        new = dict(old, revision="new", sentences=[dict(row, units=[]), sibling])
        index = {"documents": [dict(number=7, revision="new", state="bulk"),
                               dict(number=8, revision="stable", state="bulk")]}
        with (patch.object(worker, "document_at_revision", return_value=old),
              patch.object(worker, "load", return_value=new)):
            effective, applied, returned, parent, dropped = worker.plan_review(Path("."), "main", index, payload)
        self.assertEqual(effective["operations"], [unaffected])
        self.assertEqual(effective["revisions"], {"8": "stable"})
        self.assertEqual(applied, [8])
        self.assertEqual(returned, [dict(doc=7, revision="new", replay=[0, 2],
                                         reason="document 7, sentence 9: edited sentence changed")])
        self.assertIsNone(parent)
        self.assertEqual(dropped, [])

    def test_followup_resolves_only_its_documents_and_closes_ancestors(self):
        index, ledger = {}, {}
        first = dict(number=5, body="original")
        returned = [dict(doc=7), dict(doc=8)]
        self.assertEqual(worker.record_outcome(index, ledger, first, {"submission": "root"}, [6], returned, None, []), [])
        second = dict(number=6, body="follow-up")
        self.assertEqual(worker.record_outcome(index, ledger, second, {"submission": "child"}, [],
                                               [dict(doc=7)], "root", [8]), [])
        self.assertEqual(index["submission_receipts"]["root"]["returned"], [dict(doc=7, child="child")])
        third = dict(number=7, body="final")
        self.assertEqual(worker.record_outcome(index, ledger, third, {"submission": "last"}, [7], [], "child", []),
                         [[7, worker.body_digest(third)], [6, worker.body_digest(second)], [5, worker.body_digest(first)]])
        self.assertTrue(index["submission_receipts"]["root"]["resolved"])
        self.assertTrue(worker.has_receipt(index, 5, "root"))

    def test_reconciles_untouched_rows_and_fulfilled_unskip_but_holds_an_overlap(self):
        approve = dict(op="approve_bulk", doc=7)
        unskip = dict(op="unskip", doc=7, sentence=9)
        reading = dict(op="reading", doc=7, sentence=11)
        payload = dict(format="ja-yomi-review-issue-v1", revisions={"7": "old"},
                       operations=[approve, unskip, reading])
        skipped = dict(number=9, status="skip_alphabet", text="原文")
        restored = {**skipped, "status": "draft", "unskipped": True}
        edited = dict(number=11, status="draft", text="編集")
        other = dict(number=13, status="draft", text="確認")
        old = dict(number=7, state="bulk", revision="old", sentences=[skipped, edited, other])
        new = {**old, "revision": "new", "sentences": [restored, edited, {**other, "units": []}]}
        index = {"documents": [dict(number=7, revision="new", state="bulk")]}
        with (patch.object(worker, "document_at_revision", return_value=old),
              patch.object(worker, "load", return_value=new)):
            self.assertEqual(worker.reconcile_revisions(Path("."), "main", index, payload),
                             {**payload, "revisions": {"7": "new"}, "operations": [approve, reading]})
            new["sentences"][1] = {**edited, "units": []}
            with self.assertRaisesRegex(worker.RevisionConflict, "document 7, sentence 11"):
                worker.reconcile_revisions(Path("."), "main", index, payload)
        self.assertEqual(payload["operations"], [approve, unskip, reading])
        self.assertEqual(payload["revisions"], {"7": "old"})

    def test_open_issues_reads_every_page_and_skips_missing_authors(self):
        def page(*nodes):
            return {"data": {"repository": {"issues": {"nodes": nodes}}}}

        author = {"login": "reviewer"}
        pages = [page(dict(number=7, body="", author=None), dict(number=8, body="first", author=author)),
                 page(dict(number=9, body="second", author=author))]
        with patch.object(worker, "gh", return_value=pages) as gh:
            self.assertEqual(worker.open_issues(), [dict(number=8, body="first", user=author),
                                                    dict(number=9, body="second", user=author)])
        self.assertEqual(gh.call_args.args[:3], ("graphql", "--paginate", "--slurp"))

    def test_recovers_pushed_release_without_reimporting_or_closing_early(self):
        with TemporaryDirectory() as temporary:
            directory = Path(temporary)
            pending = directory / "pending"
            pending.mkdir()
            job = dict(number=5, submission="submit", base="before", body="body")
            (pending / "job.json").write_bytes(json_bytes(job))
            deployed = {"submission_receipts": {"submit": {"status": "applied", "issue": 5}}}

            with (patch.object(worker, "git", return_value=json_bytes(deployed).decode()) as git,
                  patch.object(worker, "live_index", side_effect=[{}, deployed]),
                  patch.object(worker, "retry_failed_deployment") as retry,
                  patch.object(worker, "commit_bundle") as commit,
                  patch.object(worker, "promote_private") as promote,
                  patch.object(worker, "close_published") as close):
                worker.publish_pending(directory, directory, "published")
                self.assertTrue(pending.is_dir())
                close.assert_not_called()
                retry.assert_called_once_with("published")
                worker.publish_pending(directory, directory, "published")
                close.assert_called_once_with(5, "body")
                self.assertFalse(pending.exists())
                commit.assert_not_called()
                promote.assert_not_called()
                self.assertEqual(git.call_count, 2)

    def test_tick_imports_next_issue_as_soon_as_dictionary_release_is_live(self):
        with TemporaryDirectory() as temporary:
            directory = Path(temporary)
            pending = directory / "pending"
            pending.mkdir()
            job = dict(kind="dictionary", number=119, submission="previous", close=[])
            (pending / "job.json").write_bytes(json_bytes(job))
            deployed = dict(submission_receipts={"previous": dict(status="applied", issue=119)})
            (directory / "docs").mkdir()
            (directory / "docs/index.json").write_bytes(json_bytes(deployed))
            issue = dict(number=120, user=dict(login="reviewer"), body="next")

            def stage_next(*args):
                pending.mkdir()
                (pending / "job.json").write_bytes(json_bytes(dict(number=120, submission="next", base="published")))

            with (patch.object(worker, "initialize_checkout", return_value=directory),
                  patch.object(worker, "git", side_effect=lambda repo, cmd, *args:
                               json_bytes(deployed).decode() if cmd == "show" else "published"),
                  patch.object(worker, "live_index", side_effect=[{}, deployed, deployed]),
                  patch.object(worker, "retry_failed_deployment"),
                  patch.object(worker, "open_issues", return_value=[issue]) as issues,
                  patch.object(worker, "parse_submission", return_value=dict(submission="next")),
                  patch.object(worker, "plan_review", return_value="plan"),
                  patch.object(worker, "stage_issue", side_effect=stage_next) as stage,
                  patch.object(worker, "commit_bundle") as commit,
                  patch.object(worker, "promote_private")):
                worker.tick(directory, {"reviewer"})
                issues.assert_not_called()
                worker.tick(directory, {"reviewer"})
                issues.assert_called_once()
                stage.assert_called_once_with(directory, directory, "published", issue, dict(submission="next"), "plan")
                commit.assert_called_once_with(directory, pending, dict(number=120, submission="next", base="published"))

    def test_failed_push_preserves_pending_release(self):
        with TemporaryDirectory() as temporary:
            directory = Path(temporary)
            pending = directory / "pending"
            pending.mkdir()
            (pending / "job.json").write_bytes(json_bytes(
                dict(number=5, submission="submit", base="before", body="body")))
            with (patch.object(worker, "git", side_effect=["{}", OSError("unreachable")]),
                  patch.object(worker, "commit_bundle"), patch.object(worker, "promote_private"),
                  patch.object(worker, "close_published") as close):
                with self.assertRaises(OSError):
                    worker.publish_pending(directory, directory, "before")
                self.assertTrue(pending.is_dir())
                close.assert_not_called()

    def test_changed_issue_stays_open(self):
        gh = Mock(return_value={"state": "open", "body": "changed"})
        with patch.object(worker, "gh", gh):
            worker.close_published(5, worker.body_digest({"body": "original"}))
        gh.assert_called_once_with(f"repos/{worker.REPO}/issues/5")

    def test_retries_only_failed_pages_builds_within_attempt_limit(self):
        run = dict(path="dynamic/pages/pages-build-deployment", id=1, conclusion="failure", run_attempt=2)
        with (patch.object(worker, "gh", return_value={"workflow_runs": [run]}),
              patch.object(worker.subprocess, "run") as rerun):
            worker.retry_failed_deployment("revision")
            run["run_attempt"] = 3
            worker.retry_failed_deployment("revision")
        rerun.assert_called_once_with(["gh", "run", "rerun", "1", "--failed", "--repo", worker.REPO],
                                      check=True, timeout=60, stderr=worker.subprocess.PIPE)


if __name__ == "__main__":
    unittest.main()
