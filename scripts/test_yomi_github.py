import io
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import call, patch
from urllib.error import HTTPError

import run_yomi_issue_worker as worker
from yomi_github import GitHubUnavailable, run_scheduled


class GitHubTests(unittest.TestCase):
    def setUp(self):
        self.sleep = self.enterContext(patch("yomi_github.time.sleep"))
        self.log = self.enterContext(patch("sys.stderr", new_callable=io.StringIO))

    def test_api_recovers(self):
        errors = [subprocess.CalledProcessError(1, "gh", stderr=message)
                  for message in (b"gh: HTTP 503", b"gh: HTTP 504")]
        with patch("subprocess.check_output", side_effect=[*errors, b'{"ok":true}']):
            self.assertTrue(worker.gh("repos/test")["ok"])
        self.assertEqual(self.sleep.call_args_list, [call(1), call(2)])

    def test_pages_deferred_then_resumes(self):
        error = HTTPError("url", 502, "bad gateway", {}, None)
        with patch("run_yomi_batch.urlopen", side_effect=[error] * 3 + [io.BytesIO(b'{}')]) as get:
            run_scheduled(lambda: worker.live_index("rev"))
            self.assertEqual(get.call_count, 3)
            self.assertIn("deferring", self.log.getvalue())
            self.assertEqual(worker.live_index("rev"), {})

    def test_interrupted_push_keeps_pending_job(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            pending = root / "pending"
            pending.mkdir()
            job = dict(number=5, submission="submit", base="before", body="body")
            (pending / "job.json").write_text(json.dumps(job))
            failures = [subprocess.CalledProcessError(128, "git", stderr=message)
                        for message in ("ssh: Could not resolve hostname github.com",
                                        "Connection timed out during banner exchange")]
            with (patch("subprocess.check_output", side_effect=[
                    "{}", *failures, subprocess.TimeoutExpired("git", 120)]) as git,
                  patch.object(worker, "commit_bundle") as commit,
                  patch.object(worker, "promote_private"),
                  patch.object(worker, "close_published") as close):
                run_scheduled(lambda: worker.publish_pending(root, root, "before"))
                self.assertEqual(git.call_count, 4)
                self.assertTrue(all(c.kwargs["timeout"] == 120 for c in git.call_args_list))
                commit.assert_called_once()
                close.assert_not_called()
                self.assertEqual(json.loads((pending / "job.json").read_text()), job)
                self.assertIn("deferring", self.log.getvalue())

    def test_close_rechecks_state_after_timeout(self):
        issue = {"state": "open", "body": "original"}
        with patch("subprocess.check_output", side_effect=[
                json.dumps(issue), subprocess.TimeoutExpired("gh", 60), '{"state":"closed"}']) as gh:
            for _ in range(2):
                run_scheduled(lambda: worker.close_published(1, worker.body_digest(issue)))
            self.assertEqual(sum("PATCH" in c.args[0] for c in gh.call_args_list), 1)
            self.sleep.assert_not_called()

    def test_permanent_errors_surface(self):
        for message in ("Permission denied (publickey)", "rejected (non-fast-forward)", "gh: HTTP 403"):
            error = subprocess.CalledProcessError(1, "git", stderr=message)
            with patch("subprocess.check_output", side_effect=error), self.assertRaises(type(error)):
                run_scheduled(lambda: worker.git(".", "push"))
        with patch("subprocess.check_output", return_value=b"broken"), self.assertRaises(ValueError):
            run_scheduled(lambda: worker.gh("repos/test"))
        self.sleep.assert_not_called()

    def test_throttling_defers_immediately(self):
        with patch("run_yomi_batch.urlopen", side_effect=HTTPError("url", 429, "", {}, None)):
            with self.assertRaises(GitHubUnavailable):
                worker.live_index("rev")
        self.sleep.assert_not_called()
