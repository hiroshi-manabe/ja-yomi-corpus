"""Import one queued GitHub review issue and advance its Pages deployment."""
import argparse
from fcntl import LOCK_EX, LOCK_NB, flock
from hashlib import sha256
import json
import os
from pathlib import Path
import re
from shutil import copyfile, rmtree
import subprocess
import sys
from tempfile import NamedTemporaryFile, TemporaryDirectory
from uuid import UUID, uuid4

from yomi_github import github, run_scheduled
from apply_yomi_review_issue import (ACTIONS, GENERATED, HISTORY_ISSUE, REVIEWED, candidate_vote_key,
                                    eligible_votes, load, proposal_occurrences, provisional_b_members, provisional_b_reviews,
                                    restore_skipped_rows)
from run_yomi_batch import LIVE, PAGES_LOCK, git, pages_index
from yomi_api_cache import json_bytes
from yomi_boundary_joins import DICTIONARY_JOIN_FILE, JOIN_FILE
from yomi_pages_search import prune_search_shards

ROOT = Path(__file__).resolve().parents[1]
REPO = "hiroshi-manabe/ja-yomi-corpus-data"
REMOTE = f"git@github.com:{REPO}.git"
STATE = ROOT / "local-data/review-import/state.json"
FILES = {"reviewed.json": REVIEWED, "boundary-joins.json": JOIN_FILE,
         "dictionary-boundary-joins.json": DICTIONARY_JOIN_FILE, "state.json": STATE}
FENCE = re.compile(r"\s*```json\s+(.*?)\s*```\s*", re.S)
OPEN_ISSUES_QUERY = """query($owner: String!, $name: String!, $endCursor: String) {
  repository(owner: $owner, name: $name) {
    issues(states: OPEN, orderBy: {field: CREATED_AT, direction: ASC}, first: 100, after: $endCursor) {
      nodes { number body author { login } }
      pageInfo { hasNextPage endCursor }
    }
  }
}"""


def gh(*args):
    # If closing timed out, check the issue state and body again next tick.
    raw = github("gh api", lambda: subprocess.check_output(
        ["gh", "api", *args], timeout=60, stderr=subprocess.PIPE), retry="PATCH" not in args)
    return json.loads(raw)


def open_issues():
    owner, name = REPO.split("/", 1)
    pages = gh("graphql", "--paginate", "--slurp", "-f", f"owner={owner}", "-f", f"name={name}",
               "-f", f"query={OPEN_ISSUES_QUERY}")
    return [dict(number=issue["number"], body=issue["body"], user=issue["author"])
            for page in pages for issue in page["data"]["repository"]["issues"]["nodes"]
            if issue and issue["author"]]


def body_digest(issue):
    return sha256((issue.get("body") or "").encode()).hexdigest()


def parse_submission(issue):
    match = FENCE.fullmatch(issue.get("body") or "")
    if not match:
        return None
    payload = json.loads(match[1])
    if not isinstance(payload, dict) or payload.get("format") not in {"ja-yomi-review-issue-v1", HISTORY_ISSUE}:
        return None
    identifier = payload.get("submission")
    if not isinstance(identifier, str) or str(UUID(identifier)) != identifier:
        raise ValueError("Invalid submission identifier")
    return payload


def has_receipt(index, number, submission):
    receipt = index.get("submission_receipts", {}).get(submission, {})
    return receipt.get("issue") == number and receipt.get("status") in {"applied", "returned"}


class RevisionConflict(ValueError):
    """The submitted edits need to be checked against the current documents."""


def document_at_revision(repo, upstream, number, revision):
    path = f"docs/documents/{number}.json"
    for commit in git(repo, "log", "--format=%H", "--diff-filter=AM", upstream, "--", path).splitlines():
        document = json.loads(git(repo, "show", f"{commit}:{path}"))
        if document["revision"] == revision:
            return document
    raise RevisionConflict(f"document {number}: submitted revision unavailable")


def compatible_split_readings(old, new):
    latest = new.get("split_readings", {})
    return all(latest.get(surface) == readings for surface, readings in old.get("split_readings", {}).items())


def provisional_b_changed(before, after):
    return (provisional_b_reviews(before) != provisional_b_reviews(after)
            or provisional_b_members(before) != provisional_b_members(after))


def detail_review_row(row):
    """Keep only dictionary badges that may affect a detail target."""
    targets = row.get("detail", ())

    def relevant(badge):
        if not targets:
            return False
        if not badge.get("span"):
            return True
        start, end = badge["span"]
        return any(not note.get("span") or start < note["span"][1] and note["span"][0] < end
                   for note in targets)

    def scoped(item):
        return {**item, "dictionary": [badge for badge in item.get("dictionary", ()) if relevant(badge)]}

    context = scoped(row)
    if "restorable" in row:
        context["restorable"] = scoped(row["restorable"])
    return context


def reconcile_revisions(repo, upstream, index, payload):
    if payload["format"] == HISTORY_ISSUE:
        return payload
    operations = payload["operations"]
    revisions = payload["revisions"]
    ids = {op["doc"] for op in operations}
    if any(type(number) is not int for number in ids) or {str(n) for n in ids} != revisions.keys():
        raise ValueError("Invalid document revisions")
    entries = {entry["number"]: entry for entry in index["documents"]}
    updated = dict(revisions)
    redundant = set()
    for number in sorted(ids):
        old_revision = revisions[str(number)]
        entry = entries.get(number)
        if entry is None or entry.get("state") == "excluded":
            raise RevisionConflict(f"document {number}: document unavailable")
        if old_revision == entry["revision"]:
            continue
        if not isinstance(old_revision, str):
            raise ValueError("Invalid document revision")
        old = document_at_revision(repo, upstream, number, old_revision)
        new = load(repo / "docs/documents" / f"{number}.json")
        if new["revision"] != entry["revision"]:
            raise RuntimeError(f"Document {number} revision differs from the Pages index")
        metadata = {"revision", "sentences"}
        if compatible_split_readings(old, new):
            metadata.add("split_readings")
        if not any(op["doc"] == number and op.get("group") for op in operations):
            # Older submissions did not opt in to repeated-expression edits.
            metadata.add("repeated_expressions")
        if any(old.get(key) != new.get(key) for key in (old.keys() | new.keys()) - metadata):
            raise RevisionConflict(f"document {number}: document metadata changed")
        previous = {row["number"]: row for row in old["sentences"]}
        current = {row["number"]: row for row in new["sentences"]}
        if (list(previous) != list(current)
                or any(previous[sid].get("text") != row.get("text") for sid, row in current.items())):
            raise RevisionConflict(f"document {number}: sentence selection changed")

        def dictionary(row):
            return row.get("dictionary", row.get("restorable", {}).get("dictionary", []))

        context_badges_only = (
            new.get("state") == "detail" and "dictionary_review" not in payload
            and any(op["doc"] == number and op["op"] == "approve_details" for op in operations)
            and all(detail_review_row(previous[sid]) == detail_review_row(row) for sid, row in current.items())
        )
        for sid, row in current.items():
            if not context_badges_only and dictionary(previous[sid]) != dictionary(row):
                raise RevisionConflict(f"document {number}, sentence {sid}: dictionary candidates changed")
            if provisional_b_changed(previous[sid], row):
                raise RevisionConflict(f"document {number}, sentence {sid}: provisional B review changed")
        for position, op in enumerate(operations):
            if op["doc"] != number:
                continue
            sid = op.get("sentence")
            if sid is None:
                if op["op"] not in {"approve_bulk", "approve_details"} and previous != current:
                    raise RevisionConflict(f"document {number}: document-wide edit overlaps changes")
            elif sid not in current:
                raise RevisionConflict(f"document {number}, sentence {sid}: sentence unavailable")
            elif previous[sid] != current[sid]:
                before, after = previous[sid], current[sid]
                if context_badges_only and before.get("detail"):
                    # A comment is sent back for exactly the row's detail ranges.
                    if op["op"] == "review_comment" or (op["op"] == "replace_range" and op.get("span")
                            and any(op["span"] == note.get("span") for note in before["detail"])):
                        continue
                if (op == {"op": "unskip", "doc": number, "sentence": sid}
                        and before["status"].startswith("skip_") and after.get("unskipped")
                        and after["status"] in {"draft", "boundary_review"}
                        and any(other["doc"] == number and other.get("sentence") is None
                                and other["op"] in {"approve_bulk", "approve_details"} for other in operations)):
                    redundant.add(position)
                else:
                    raise RevisionConflict(f"document {number}, sentence {sid}: edited sentence changed")
        updated[str(number)] = entry["revision"]
    if updated == revisions:
        return payload
    return {**payload, "revisions": updated,
            "operations": [op for position, op in enumerate(operations) if position not in redundant]}


def return_preview(repo, upstream, entry, old_revision, operations):
    if not entry or entry["state"] == "excluded":
        return []
    number = entry["number"]
    current = load(repo / "docs/documents" / f"{number}.json")
    try:
        original = document_at_revision(repo, upstream, number, old_revision)
    except RevisionConflict:
        return []
    if (not compatible_split_readings(original, current) or any(
            original.get(key) != current.get(key) for key in
            (original.keys() | current.keys()) - {"revision", "sentences", "split_readings"})):
        return []
    before = {row["number"]: row for row in original["sentences"]}
    after = {row["number"]: row for row in current["sentences"]}
    changed_b = any(provisional_b_changed(before.get(sid, {}), row)
                    for sid, row in after.items())
    if any(op.get("sentence") is None and op["op"] not in {"approve_bulk", "approve_details"}
           for _, op in operations):
        return []
    return [pos for pos, op in operations if (op.get("sentence") is None and not changed_b)
            or (op.get("sentence") in after and before.get(op["sentence"]) == after[op["sentence"]])]


def filter_dictionary(repo, review, operations):
    approvals = {op["doc"] for op in operations if op["op"] in {"approve_bulk", "approve_details"}}
    docs = {number: load(repo / "docs/documents" / f"{number}.json") for number in approvals}
    restore_skipped_rows(docs, operations)
    excluded = {(op["doc"], op.get("sentence")) for op in operations if op["op"] == "exclude"}
    keys = {key for _, _, _, key in proposal_occurrences(docs)}
    matches = {}
    for number, row, entry in eligible_votes(docs, approvals):
        if (number, None) not in excluded and (number, row["number"]) not in excluded:
            matches.setdefault(candidate_vote_key(entry), []).append(entry["decision"].get("proposal"))
    result = {"disabled": [key for key in review["disabled"] if key in keys]}
    if "enabled" in review:
        result["enabled"] = {key: proposal for key, proposal in review["enabled"].items()
                             if key in matches and (proposal is None or proposal in matches[key])}
    return result


def plan_review(repo, upstream, index, payload):
    parent = payload.get("return_of")
    dropped = payload.get("drop_returned", [])
    if payload["format"] == HISTORY_ISSUE:
        if parent or dropped:
            raise ValueError("Dictionary history is not a returned document submission")
        return payload, [], [], None, []
    revisions = payload["revisions"]
    operations = payload["operations"]
    if (not isinstance(revisions, dict) or not isinstance(operations, list) or len(operations) > 3000
            or not isinstance(dropped, list) or any(type(n) is not int for n in dropped)
            or len(set(dropped)) != len(dropped)):
        raise ValueError("Invalid review scope")
    groups = {}
    for pos, op in enumerate(operations):
        if type(op["doc"]) is not int or op["op"] not in ACTIONS:
            raise ValueError("Invalid operation")
        groups.setdefault(op["doc"], []).append((pos, op))
    if (set(revisions) != {str(n) for n in groups} or set(dropped) & groups.keys()
            or not (groups or dropped)):
        raise ValueError("Invalid document revisions")
    if parent:
        receipt = index.get("submission_receipts", {}).get(parent, {})
        allowed = {entry["doc"] for entry in receipt.get("returned", []) if not entry.get("child")}
        if not groups.keys() | set(dropped) <= allowed:
            raise ValueError("Resubmission includes documents outside the return")
    elif dropped or "return_of" in payload:
        raise ValueError("Missing return reference")

    effective = {key: val for key, val in payload.items() if key not in {"return_of", "drop_returned"}}
    entries = {entry["number"]: entry for entry in index["documents"]}
    accepted, returned, updated = [], [], {}
    for number, indexed in groups.items():
        submitted = dict(format=payload["format"], revisions={str(number): revisions[str(number)]},
                         operations=[op for _, op in indexed])
        if "dictionary_review" in payload:
            submitted["dictionary_review"] = payload["dictionary_review"]
        try:
            result = reconcile_revisions(repo, upstream, index, submitted)
        except RevisionConflict as conflict:
            entry = entries.get(number)
            returned.append(dict(doc=number, reason=str(conflict), revision=entry and entry["revision"],
                                 replay=return_preview(repo, upstream, entry, revisions[str(number)], indexed)))
        else:
            updated.update(result["revisions"])
            accepted.extend((pos, op) for pos, op in indexed if op in result["operations"])
    if not updated:
        return None, [], returned, parent, dropped
    effective.update(revisions=updated, operations=[op for _, op in sorted(accepted)])
    if (returned or parent) and "dictionary_review" in effective:
        effective["dictionary_review"] = filter_dictionary(repo, effective["dictionary_review"], effective["operations"])
    return effective if effective != payload else payload, list(map(int, updated)), returned, parent, dropped


def record_outcome(index, ledger, issue, payload, applied, returned, parent, dropped):
    receipts = index.setdefault("submission_receipts", {})
    submission = payload["submission"]
    originals = ledger.setdefault("submissions", {})
    original = originals.setdefault(submission, {})
    original.update(digest=sha256(json_bytes(payload)).hexdigest(), body_digest=body_digest(issue),
                    issue=issue["number"], parent=parent)
    if returned:
        receipts[submission] = dict(issue=issue["number"], status="returned", applied=applied, returned=returned,
                                    body_digest=body_digest(issue))
    else:
        receipts[submission] = dict(issue=issue["number"], status="applied")
    close = [] if returned else [[issue["number"], body_digest(issue)]]
    resolved = set(applied) | set(dropped)
    forwarded = {entry["doc"] for entry in returned}
    if parent and forwarded:
        for item in receipts[parent]["returned"]:
            if item["doc"] in forwarded:
                item["child"] = submission
    while parent and resolved:
        receipt = receipts[parent]
        receipt["returned"] = [entry for entry in receipt["returned"] if entry["doc"] not in resolved]
        if not receipt["returned"]:
            receipt["resolved"] = True
            close.append([receipt["issue"], originals[parent]["body_digest"]])
        parent = originals[parent].get("parent")
    return close


def live_index(revision):
    return pages_index(LIVE + "index.json?review=" + revision)


def retry_failed_deployment(revision):
    runs = gh(f"repos/{REPO}/actions/runs?head_sha={revision}")["workflow_runs"]
    run = next((run for run in runs if run["path"] == "dynamic/pages/pages-build-deployment"), None)
    if not run or run["conclusion"] != "failure":
        return
    if run["run_attempt"] >= 3:
        print(f"Pages run {run['id']} failed three times and needs review", flush=True)
        return
    command = ["gh", "run", "rerun", str(run["id"]), "--failed", "--repo", REPO]
    github("Pages rerun", lambda: subprocess.run(command, check=True, timeout=60, stderr=subprocess.PIPE),
           retry=False)
    print(f"Retrying failed Pages run {run['id']}", flush=True)


def write_private(path, content):
    with NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)
        try:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)


def fingerprint(path):
    return sha256(path.read_bytes()).hexdigest() if path.exists() else None


def initialize_checkout(directory):
    repo = directory / "checkout"

    def clone_checkout():
        with TemporaryDirectory(dir=directory) as scratch:
            clone = Path(scratch) / "checkout"
            subprocess.run(["/usr/bin/git", "clone", "--quiet", "--branch", "main", REMOTE, str(clone)],
                           check=True, timeout=120, stderr=subprocess.PIPE)
            clone.rename(repo)

    if not repo.exists():
        github("git clone", clone_checkout)
    if git(repo, "remote", "get-url", "origin") != REMOTE or git(repo, "branch", "--show-current") != "main":
        raise ValueError("Unexpected Pages checkout configuration")
    return repo


def published_job(index, job):
    if job.get("kind") == "dictionary":
        return (has_receipt(index, job["number"], job["submission"])
                and all(item["submission"] != job["submission"] for item in index.get("dictionary_pending", ())))
    return has_receipt(index, job["number"], job["submission"])


def commit_bundle(repo, pending, job):
    head = git(repo, "rev-parse", "HEAD")
    if head != job["base"]:
        existing = json.loads(git(repo, "show", "HEAD:docs/index.json"))
        if published_job(existing, job):
            return
        raise ValueError("The worker checkout has an unexpected commit")
    # This checkout belongs to the worker. Reset an interrupted copy before retrying.
    git(repo, "reset", "--hard", head)
    docs = repo / "docs"
    for file in (pending / "pages").rglob("*.json"):
        destination = docs / file.relative_to(pending / "pages")
        destination.parent.mkdir(exist_ok=True)
        copyfile(file, destination)
    if (shards := load(docs / "index.json").get("search_shards")) is not None:
        prune_search_shards(docs, shards)
    git(repo, "add", "--", "docs")
    git(repo, "diff", "--cached", "--check")
    title = "Publish dictionary results for" if job.get("kind") == "dictionary" else "Apply corpus review"
    git(repo, "commit", "-m", f"{title} issue #{job['number']}")


def promote_private(pending, job):
    with (GENERATED / "review-import.lock").open("a") as lock:
        flock(lock, LOCK_EX)
        for name, path in FILES.items():
            if fingerprint(path) not in (job["before"][name], fingerprint(pending / name)):
                raise ValueError(f"{name} changed during import. Review the pending release.")
        for name, path in FILES.items():
            staged = pending / name
            if staged.exists() and fingerprint(path) != fingerprint(staged):
                write_private(path, staged.read_bytes())


def publish_pending(directory, repo, upstream):
    """Return the confirmed revision, or None while Pages is still deploying."""
    pending = directory / "pending"
    job = load(pending / "job.json")
    number = job["number"]
    remote_index = json.loads(git(repo, "show", f"{upstream}:docs/index.json"))
    if not published_job(remote_index, job):
        if upstream != job["base"]:
            raise ValueError(f"Pages changed during issue #{number}. Review the staged release before publishing.")
        commit_bundle(repo, pending, job)
        promote_private(pending, job)
        git(repo, "push", "origin", "HEAD:main")
        print(f"Issue #{number}: pushed the staged bundle", flush=True)
        upstream = git(repo, "rev-parse", "HEAD")
    if not published_job(live_index(upstream), job):
        retry_failed_deployment(upstream)
        print(f"Issue #{number}: waiting for the live Pages receipt", flush=True)
        return
    for target, digest in job["close"] if "close" in job else [[number, job["body"]]]:
        close_published(target, digest)
    finished = directory / f".finished-{uuid4()}"
    pending.rename(finished)
    rmtree(finished)
    return upstream


def close_published(number, expected_body):
    endpoint = f"repos/{REPO}/issues/{number}"
    current = gh(endpoint)
    if current["state"] == "closed":
        return
    if body_digest(current) != expected_body:
        print(f"Issue #{number}: issue body changed after processing; leaving it open", flush=True)
        return
    result = gh("--method", "PATCH", endpoint, "-f", "state=closed", "-f", "state_reason=completed")
    if result["state"] != "closed" or result["state_reason"] != "completed":
        raise ValueError(f"GitHub did not confirm issue #{number} closed as completed")
    print(f"Issue #{number}: confirmed live on Pages and closed as completed", flush=True)


def stage_issue(directory, repo, upstream, issue, payload, plan):
    effective, applied, returned, parent, dropped = plan
    number, submission = issue["number"], payload["submission"]
    with TemporaryDirectory(dir=directory) as temporary:
        staged = Path(temporary) / "release"
        staged.mkdir()
        with (GENERATED / "review-import.lock").open("a") as lock:
            flock(lock, LOCK_EX)
            for name, path in FILES.items():
                if path.exists():
                    copyfile(path, staged / name)
        before = {name: fingerprint(staged / name) for name in FILES}
        index_path = staged / "pages/index.json"
        ledger_path = staged / "state.json"
        if effective is not None:
            issue_path = staged / "issue.json"
            body = issue["body"] if effective is payload else json_bytes(effective).decode()
            issue_path.write_bytes(json_bytes(dict(number=number, body=body,
                                                   author={"login": issue["user"]["login"]})))
            result = subprocess.run(
                [sys.executable, str(ROOT / "scripts/apply_yomi_review_issue.py"), str(repo / "docs"), str(issue_path),
                 str(staged / "pages"), str(ledger_path), "--lexicon", str(staged / "reviewed.json"),
                 "--boundary-joins", str(staged / "boundary-joins.json"), "--dictionary-boundary-joins",
                 str(staged / "dictionary-boundary-joins.json"), "--defer-dictionary"],
                capture_output=True, text=True, timeout=1800,
            )
            if result.returncode:
                write_private(directory / f"issue-{number}-error.log", result.stderr.encode())
                if re.search(r"(?m)^(?:ValueError|KeyError|TypeError|IndexError):", result.stderr):
                    return "validation failed"
                raise RuntimeError(f"Issue #{number} import failed; see issue-{number}-error.log")
            if not index_path.exists() or not has_receipt(load(index_path), number, submission):
                return "stale or already recorded without a new Pages bundle"
            index = load(index_path)
        else:
            index = load(repo / "docs/index.json")
            index_path.parent.mkdir()
        ledger = load(ledger_path) if ledger_path.exists() else {}
        close = record_outcome(index, ledger, issue, payload, applied, returned, parent, dropped)
        write_private(ledger_path, json_bytes(ledger))
        write_private(index_path, json_bytes(index))
        current = gh(f"repos/{REPO}/issues/{number}")
        if current["state"] != "open" or body_digest(current) != body_digest(issue):
            return "issue changed during import"
        job = dict(number=number, submission=submission, body=body_digest(issue), base=upstream, before=before, close=close)
        write_private(staged / "job.json", json_bytes(job))
        staged.rename(directory / "pending")
        print(f"Issue #{number}: staged import, {len(applied)} documents applied, "
              f"{len(returned)} documents returned", flush=True)
    return None


def tick(directory, reviewers):
    repo = initialize_checkout(directory)
    git(repo, "fetch", "--quiet", "origin", "main")
    upstream = git(repo, "rev-parse", "origin/main")
    if (directory / "pending").is_dir():
        upstream = publish_pending(directory, repo, upstream)
        if upstream is None:
            return
    git(repo, "merge", "--ff-only", "--quiet", upstream)
    if git(repo, "rev-parse", "HEAD") != upstream:
        raise ValueError("The Pages checkout is ahead of GitHub without a pending release")
    index = load(repo / "docs/index.json")
    held_path = directory / "held.json"
    held = load(held_path) if held_path.exists() else {}
    for issue in open_issues():
        if issue["user"]["login"] not in reviewers:
            continue
        number, digest = str(issue["number"]), body_digest(issue)
        if held.get(number) == digest:
            continue
        try:
            payload = parse_submission(issue)
        except ValueError:
            failure = "invalid issue payload"
        else:
            if payload is None:
                continue
            submission = payload["submission"]
            if has_receipt(index, issue["number"], submission):
                ledger = load(STATE).get("submissions", {}) if STATE.exists() else {}
                if (ledger.get(submission, {}).get("digest") != sha256(json_bytes(payload)).hexdigest()):
                    failure = "issue payload differs from the applied import"
                elif index["submission_receipts"][submission]["status"] == "returned":
                    continue
                else:
                    if has_receipt(live_index(upstream), issue["number"], submission):
                        close_published(issue["number"], digest)
                    continue
            else:
                try:
                    plan = plan_review(repo, upstream, index, payload)
                except (KeyError, TypeError, ValueError):
                    failure = "invalid issue payload or return scope"
                else:
                    failure = stage_issue(directory, repo, upstream, issue, payload, plan)
                    if failure is None:
                        publish_pending(directory, repo, upstream)
                        return
        held[number] = digest
        write_private(held_path, json_bytes(held))
        print(f"Issue #{number}: {failure}; left open for review", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="Private worker directory")
    parser.add_argument("--reviewer", action="append", required=True, help="GitHub login approved for auto-import")
    args = parser.parse_args()
    os.umask(0o077)
    directory = args.directory.resolve()
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    GENERATED.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (directory / "worker.lock").open("a") as lock:
        try:
            flock(lock, LOCK_EX | LOCK_NB)
        except BlockingIOError:
            return
        PAGES_LOCK.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with PAGES_LOCK.open("a") as publication:
            flock(publication, LOCK_EX)
            tick(directory, set(args.reviewer))


if __name__ == "__main__":
    run_scheduled(main)
