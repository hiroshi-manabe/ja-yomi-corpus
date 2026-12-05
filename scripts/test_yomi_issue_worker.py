"""Check that the review worker closes issues only after Pages confirms publication."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

import run_yomi_issue_worker as worker
from yomi_api_cache import json_bytes


class IssueWorkerTests(unittest.TestCase):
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
                                      check=True, timeout=60)


if __name__ == "__main__":
    unittest.main()
