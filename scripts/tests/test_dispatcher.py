from dataclasses import replace
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from scripts.dispatcher.demo import BODY, fixture, mock_worker
from scripts.dispatcher.queue import Queue, git
from scripts.dispatcher.tickets import Blocked, DependencyPending, GitHub, Ticket
from scripts.dispatcher.worker import Pause, failure, codex, run_checks


def issue(number, total=0, opened=0):
    return dict(number=number, title="Task", body=BODY, state="open", labels=[dict(name="agent:ready")],
                issue_dependencies_summary=dict(total_blocked_by=total, blocked_by=opened))


def dependency(number, state="open", reason=None):
    return dict(number=number, state=state, state_reason=reason,
                repository_url="https://api.github.com/repos/team/project")


class DependencyTests(unittest.TestCase):
    def setUp(self):
        self.gh = GitHub("team/project", "Owner")

    def test_oldest_independent_then_release_when_every_blocker_completed(self):
        tasks = [issue(11, 2, 1), issue(12), issue(13)]
        self.gh.api = Mock(return_value=tasks)
        self.assertEqual([12, 13], self.gh.ready())
        self.gh.api.assert_called_once()
        tasks[0] = issue(11, 2)
        self.gh.api.side_effect = [tasks, [dependency(4, "closed", "completed"),
                                           dependency(5, "closed", "completed")]]
        self.assertEqual([11, 12, 13], self.gh.ready())
        self.gh.api.assert_called_with("/issues/11/dependencies/blocked_by?per_page=100", pages=True)

    def test_non_completion_requires_review(self):
        for reason in ["not_planned", "duplicate", None]:
            self.gh.api = Mock(side_effect=[[issue(2, 1), issue(3)], [dependency(1, "closed", reason)]])
            self.assertEqual([3], self.gh.ready())

    def test_incomplete_or_failed_lookups_stop_dispatch(self):
        for responses in [[[issue(2, 1)], []], [[issue(2, 1)], RuntimeError("offline")],
                          [[dict(issue(2), issue_dependencies_summary={})]]]:
            self.gh.api = Mock(side_effect=responses)
            with self.assertRaises(RuntimeError):
                self.gh.ready()

    def test_cycle_and_closed_without_completion_visible(self):
        self.gh.api = Mock(side_effect=[
            [issue(1, 1, 1), issue(2, 1, 1), issue(3, 1), issue(4)],
            [dependency(2)], [dependency(1)], [dependency(5, "closed", "not_planned")]])
        summary = self.gh.queue_summary()
        self.assertIn("Dependency cycle", summary)
        self.assertIn("#3 review required for #5 (not planned)", summary)
        self.assertIn("Queued: 1 / Dependency holds: 3", summary)

    def test_dependency_reopened_after_selection(self):
        self.gh.api = Mock(side_effect=[issue(2), issue(2, 1, 1), [dependency(1)]])
        self.gh.check_dependencies(2)
        with self.assertRaisesRegex(DependencyPending, "waiting for #1"):
            self.gh.check_dependencies(2)


class ContractTests(unittest.TestCase):
    @patch("scripts.dispatcher.tickets.time.sleep")
    @patch("scripts.dispatcher.tickets.subprocess.run")
    def test_ci_requires_known_success_on_verified_head(self, run, sleep):
        gh = GitHub("team/project", "admin")
        ticket = Ticket(1, "[Agent] Test", BODY, "approval")
        test = dict(name="test", workflowName="CI", conclusion="SUCCESS")
        def response(checks, **changes):
            pr = dict(state="OPEN", isDraft=False, isCrossRepository=False, baseRefName="main",
                      headRefName=ticket.branch, headRefOid="abc", mergeStateStatus="CLEAN",
                      statusCheckRollup=checks)
            return Mock(stdout=json.dumps({**pr, **changes}))
        run.side_effect = [response([]), response([test], mergeStateStatus="BLOCKED"),
                           response([test]), response([test, dict(state="FAILURE")]),
                           response([test], headRefOid="changed")]
        self.assertIsNone(gh.wait_for_ci(2, ticket, "abc"))
        self.assertEqual(2, sleep.call_count)
        self.assertIn("failed", gh.wait_for_ci(2, ticket, "abc"))
        with self.assertRaises(Blocked):
            gh.wait_for_ci(2, ticket, "abc")
        gh.api = Mock(return_value={"merged": True})
        gh.merge(2, "abc")
        gh.api.assert_called_once_with("/pulls/2/merge", "PUT", {"sha": "abc", "merge_method": "squash"})

    def test_queue_explains_skips_without_processing(self):
        gh = GitHub("team/project", "")
        issues = [dict(issue(n), labels=[dict(name=x) for x in labels])
                  for n, labels in enumerate([[], ["agent:ready", "agent:blocked"],
                      ["agent:review"], ["agent:ready"], ["agent:waiting"]], 1)]
        gh.api = Mock(return_value=issues + [dict(number=6, pull_request={})])
        summary = gh.queue_summary()
        for line in ["#1 missing agent:ready", "#2 skipped agent:blocked", "#3 skipped agent:review",
                     "#4 queued", "#5 active agent:waiting"]:
            self.assertIn(line, summary)
        self.assertNotIn("#6", summary)
        gh.api.assert_called_once_with("/issues?state=open&sort=created&direction=asc&per_page=100", pages=True)
        gh.api.return_value = [issues[1], issues[3]]
        self.assertEqual([4], gh.ready())

    def test_trusted_author_queue(self):
        gh = GitHub("team/project", "Owner")
        task = dict(title="[Agent] Test", user=dict(login="owner"), body=BODY, labels=[])
        variants = [dict(title="Ordinary issue"), dict(user=dict(login="other")), dict(body=""),
                    dict(labels=[dict(name="agent:blocked")]), dict(labels=[dict(name="agent:review")]),
                    {}, dict(title="Explicit", labels=[dict(name="agent:ready")]),
                    dict(title="Roadmap", body="Overview", labels=[dict(name="agent:ready")])]
        gh.api = Mock(return_value=[dict(task, number=i, issue_dependencies_summary=issue(i)["issue_dependencies_summary"], **changes) for i, changes in enumerate(variants, 1)])
        self.assertEqual([6, 7], gh.ready())
        self.assertNotIn("labels=", gh.api.call_args.args[0])

    def test_automatic_approval_rechecked(self):
        gh = GitHub("team/project", "Owner")
        item = dict(state="OPEN", author=dict(login="owner"), title="[Agent] Test", body=BODY,
                    lastEditedAt=None, labels=dict(nodes=[], pageInfo=dict(hasNextPage=False)))
        events = []
        gh.api = lambda path, **kw: events if "events" in path else issue(1) if path == "/issues/1" else dict(permission="write")
        def response(*args, **kw):
            return Mock(stdout=json.dumps(dict(data=dict(repository=dict(issue=item)))))
        with patch("scripts.dispatcher.tickets.subprocess.run", side_effect=response):
            ticket = gh.read(1)
            item["labels"]["nodes"] = [dict(name="agent:running")]
            self.assertEqual(ticket.digest, gh.read(1).digest)
            item.update(lastEditedAt="2026-01-01", editor=dict(login="other"))
            with self.assertRaises(Blocked):
                gh.read(1)
            item["editor"]["login"] = "owner"
            self.assertNotEqual(ticket.digest, gh.read(1).digest)
            for event in [dict(event="reopened"), dict(event="unlabeled", label=dict(name="agent:ready")),
                          dict(event="renamed", actor=dict(login="other"))]:
                events[:] = [event]
                with self.assertRaises(Blocked):
                    gh.read(1)
            events.clear()
            gh.api = lambda path, **kw: [] if "events" in path else dict(permission="read")
            with self.assertRaisesRegex(Blocked, "write access"):
                gh.read(1)

    def test_preview_before_approval(self):
        github = GitHub("team/project", "")
        github.api = Mock(return_value=dict(state="open", title="[Agent] Test", body=BODY))
        self.assertIn("valid format", github.preview(1))
        github.api.assert_called_once_with("/issues/1")
        github.api.return_value["body"] = None
        with self.assertRaises(Blocked):
            github.preview(1)

    def test_title_prefix_is_optional(self):
        ticket = Ticket(1, "Expire idle custom quiz sessions", BODY, "approval")
        self.assertEqual(ticket.parse(), replace(ticket, title="[Agent] " + ticket.title).parse())
        for title in ("", "  ", "[Agent]", " [agent] "):
            with self.assertRaises(Blocked):
                replace(ticket, title=title).parse()

    def test_ticket(self):
        t = Ticket(2, "[Agent] Test", BODY, "review")
        self.assertEqual(t.parse()[0], {"README.md"})
        for body in [BODY.replace("### Scope", "### Outcome"), BODY.replace("- Include", "Include"),
                     BODY.replace("README.md", "_No response_"), BODY + "### Unknown\nfoo"]:
            with self.assertRaises(Blocked):
                replace(t, body=body).parse()
        for path in ["../README.md", "/tmp/x.md", "docs/.git/file.md", "docs/../README.md",
                     ".github/workflows/x.yml", "scripts/dispatcher/queue.py", "docs/*.md", "docs//x.md"]:
            with self.assertRaises(Blocked):
                replace(t, body=BODY.replace("README.md", path)).parse()

    def test_maintainer_must_approve_after_edit(self):
        gh = GitHub("team/project", "Maintainer")
        issue = dict(state="OPEN", lastEditedAt=None, title="[Agent] Test", body=BODY,
                     labels=dict(nodes=[dict(name="agent:ready")], pageInfo=dict(hasNextPage=False)))
        event = dict(event="labeled", label=dict(name="agent:ready"), actor=dict(login="maintainer"),
                     created_at="2026-01-01T12:01:00Z", id=123)
        issue_data = dict(number=2, state="open", issue_dependencies_summary={"total_blocked_by": 0, "blocked_by": 0})
        gh.api = lambda path, **kw: [event] if "events" in path else issue_data if path == "/issues/2" else dict(permission="write")
        def response(*args, **kw):
            return Mock(stdout=json.dumps(dict(data=dict(repository=dict(issue=issue)))))
        with patch("scripts.dispatcher.tickets.subprocess.run", side_effect=response):
            self.assertEqual(gh.read(2).approval, "123")
            issue["lastEditedAt"] = "2026-01-01T12:02:00Z"
            with self.assertRaises(Blocked):
                gh.read(2)
            issue["lastEditedAt"] = None
            event["actor"]["login"] = "outsider"
            with self.assertRaises(Blocked):
                gh.read(2)
            for labels, reason in [
                ([], "apply agent:ready"),
                (["agent:blocked"], "remove agent:blocked and have maintainer apply agent:ready"),
                (["agent:blocked", "agent:ready"], "remove agent:blocked"),
                (["agent:ready", "agent:review"], "Check the existing PR"),
            ]:
                issue["labels"]["nodes"] = [dict(name=name) for name in labels]
                with self.assertRaisesRegex(Blocked, reason) as caught:
                    gh.read(2)
                self.assertIn("team/project#2 labels: " + json.dumps(sorted(labels)), str(caught.exception))

    def test_failures(self):
        for output, kind in [("usage_limit_reached", "quota"), ("insufficient_quota", "balance"),
                             ("service unavailable", "temporary")]:
            with self.assertRaisesRegex(Pause, kind):
                failure(output)
        with self.assertRaises(Blocked):
            failure("authentication failed")

    def test_codex_report_and_no_ticket_command(self):
        def simulate(args, cwd, prompt="", **kw):
            if "login" in args:
                return 0, "Logged in using ChatGPT"
            self.assertIn("--sandbox", args)
            self.assertIn("workspace-write", args)
            self.assertNotIn(BODY, args)
            self.assertIn("README.md", prompt)
            Path(args[args.index("-o")+1]).write_text(json.dumps(
                dict(status="done", evidence=["Read the README."], tests="Content verified.")))
            return 0, ""
        with patch("scripts.dispatcher.worker.restricted", side_effect=simulate):
            self.assertIn("Read the README", codex(Path.cwd(), Ticket(1, "[Agent] Test", BODY, "1")))


class QueueTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.q = fixture(Path(folder.name).resolve())
        self.gh = self.q.gh

    def assertUnpublished(self):
        self.assertFalse(self.gh.pulls)
        self.assertFalse(git(self.q.repo, "ls-remote", "origin", "refs/heads/agent/*"))
        self.assertFalse(git(self.q.repo, "status", "--porcelain"))

    def test_worktrees_inside_repo_and_journal_outside(self):
        self.q.worker = Mock(side_effect=Pause("quota"))
        self.q.run(now=0)
        tree = self.q.repo / ".worktrees" / "issue-1"
        self.assertEqual(self.q.worktree(1), tree)
        self.assertTrue((tree / ".git").is_file())
        self.assertTrue(self.q.journal.is_file())
        self.assertFalse(self.q.journal.is_relative_to(self.q.repo))
        self.assertUnpublished()

    def test_legacy_worktree_can_still_resume(self):
        self.q.worker = Mock(side_effect=Pause("quota"))
        self.q.run(now=0)
        old = self.q.directory / "issue-1"
        git(self.q.repo, "worktree", "move", str(self.q.worktree(1)), str(old))
        self.q.worker = mock_worker
        self.assertIn("merged", self.q.run(now=3601))
        self.assertEqual(self.q.worktree(1), old)

    def test_refuse_ambiguous_or_redirected_worktrees(self):
        tree = self.q.repo / ".worktrees"
        tree.symlink_to(self.q.directory)
        with self.assertRaises(Blocked):
            self.q.worktree(1)
        tree.unlink()
        (tree / "issue-1").mkdir(parents=True)
        (self.q.directory / "issue-1").mkdir(parents=True)
        with self.assertRaises(Blocked):
            self.q.worktree(1)

    def test_empty_and_dry(self):
        self.q.worker = Mock()
        self.assertIn("eligible", self.q.run(dry=True))
        self.assertFalse(self.q.directory.exists())
        self.gh.state = "draft"
        self.assertEqual("Queue empty", self.q.run())
        self.q.worker.assert_not_called()
        self.assertFalse(self.q.journal.exists())
        self.assertUnpublished()

    def test_malformed(self):
        self.gh.ticket = replace(self.gh.ticket, body="bad")
        self.assertIn("blocked", self.q.run())
        self.assertUnpublished()

    def test_approval_revoked(self):
        def edited(tree, ticket):
            self.gh.ticket = replace(ticket, title="[Agent] New title")
            return mock_worker(tree, ticket)
        self.q.worker = edited
        self.assertIn("blocked", self.q.run())
        self.assertUnpublished()

    def test_unapproved_file(self):
        def outside(tree, ticket):
            (tree / "secret").write_text("not allowed")
            return mock_worker(tree, ticket)
        self.q.worker = outside
        self.assertIn("blocked", self.q.run())
        self.assertUnpublished()

    def test_failed_checks(self):
        self.q.verify = Mock(side_effect=Blocked("failed checks"))
        self.assertIn("blocked", self.q.run())
        self.assertUnpublished()

    def test_resume_checks_never_spends_another_turn(self):
        self.q.verify = Mock(side_effect=Blocked("Required check failed: test"))
        self.assertIn("blocked", self.q.run())
        self.gh.ticket = replace(self.gh.ticket, approval="new approval")
        self.q.worker = Mock(side_effect=AssertionError("unexpected model invocation"))
        self.q.verify = Mock(return_value=["tests passed"])
        self.assertIn("merged", self.q.run(resume=1))
        self.q.worker.assert_not_called()
        self.q.verify.assert_called_once()
        self.assertIn("Verified the README", self.gh.pulls[0]["body"])

    def test_changed_snapshot_cannot_reuse_evidence(self):
        self.q.verify = Mock(side_effect=Blocked("Required check failed: test"))
        self.q.run()
        tree = self.q.worktree(1)
        (tree / "README.md").write_text("unexpected")
        git(tree, "add", "README.md")
        with self.assertRaisesRegex(Blocked, "no longer match"):
            self.q.run(resume=1)
        self.assertUnpublished()

    def test_legacy_recovery_requires_matching_evidence(self):
        self.q.verify = Mock(side_effect=Blocked("Required check failed: test"))
        self.q.run()
        archive = next(self.q.directory.glob("1-*.json"))
        old = json.loads(archive.read_text())
        for key in ("pending", "snapshot", "content"):
            old.pop(key)
        archive.write_text(json.dumps(old))
        self.q.worker = Mock(side_effect=AssertionError("unexpected AI restart"))
        self.q.verify = Mock(return_value=["tests passed"])
        proof = self.q.directory / "proof.json"
        data = dict(number=1, base=old["base"], index=[], criteria=self.gh.ticket.parse()[1],
                    status="done", evidence=["README contains the command."], tests="Checked README.")
        proof.write_text(json.dumps(data))
        with self.assertRaisesRegex(Blocked, "Evidence does not match"):
            self.q.run(resume=1, evidence=proof)
        data["index"] = git(self.q.worktree(1), "ls-files", "--stage", "--", "README.md").splitlines()
        proof.write_text(json.dumps(data))
        self.assertIn("merged", self.q.run(resume=1, evidence=proof))
        self.q.worker.assert_not_called()

    def test_gradle_uses_private_loopback_and_preserves_failure_log(self):
        result = subprocess.CompletedProcess([], 1, stdout="test failed")
        with patch("scripts.dispatcher.worker.subprocess.run", return_value=result) as execute:
            with self.assertRaises(Blocked) as failure:
                run_checks(self.q.repo, [(".", ["./gradlew", "--offline", "test"])])
        args = execute.call_args.args[0]
        self.assertIn("--network=none", args)
        self.assertIn("--pull=never", args)
        self.assertNotIn("--volume", args)
        log = Path(str(failure.exception).split("Log: ")[1])
        self.addCleanup(log.unlink)
        self.assertEqual(log.read_text(), "test failed")
        self.assertEqual(log.stat().st_mode & 0o077, 0)

    def test_cooldown_and_resume_after_restart(self):
        def partial(tree, ticket):
            (tree / "README.md").write_text("partial")
            raise Pause("quota")
        def resume(tree, ticket):
            self.assertEqual("partial", (tree / "README.md").read_text())
            return mock_worker(tree, ticket)
        self.q.worker = partial
        self.assertIn("waiting", self.q.run(now=1))
        self.assertUnpublished()
        queue = Queue(self.q.repo, self.q.directory, self.gh, resume)
        self.assertIn("waiting", queue.run(now=3600))
        self.assertIn("merged", queue.run(now=3601))
        self.assertEqual(len(self.gh.pulls), 1)
        self.assertEqual(queue.run(), "Queue empty")

    def test_known_reset_is_respected(self):
        self.q.worker = Mock(side_effect=Pause("quota", 12000))
        self.q.run(now=0)
        self.q.run(now=12001)
        self.q.worker.assert_called_once()
        self.q.worker = mock_worker
        self.assertIn("merged", self.q.run(now=12060))

    def test_expired_transient_retries_block(self):
        self.q.worker = Mock(side_effect=Pause("temporary"))
        for now in (0, 300, 1200):
            self.assertIn("waiting", self.q.run(now=now))
        self.assertIn("blocked", self.q.run(now=4800))
        self.assertUnpublished()

    def test_balance_waits_for_explicit_retry(self):
        self.q.worker = Mock(side_effect=Pause("balance"))
        self.q.run(now=0)
        self.q.run(now=999999)
        self.q.worker.assert_called_once()
        self.q.worker = mock_worker
        self.assertIn("merged", self.q.run(retry=True))

    def test_failed_ci_keeps_pr_open(self):
        self.gh.wait_for_ci = Mock(return_value="CI failed")
        self.assertIn("review", self.q.run())
        self.assertEqual("open", self.gh.pulls[0]["state"])

    def test_new_blocker_before_start_does_not_claim_ticket(self):
        self.gh.read = Mock(side_effect=DependencyPending("#1 waiting for #2"))
        self.assertIn("waiting for #2", self.q.run())
        self.assertFalse(self.q.journal.exists())
        self.assertEqual("ready", self.gh.state)

    def test_new_dependency_during_ci_stops_merge(self):
        def reopen(*args):
            self.gh.read = Mock(side_effect=DependencyPending("#1 waiting for #2"))
        self.gh.wait_for_ci = reopen
        self.assertIn("blocked", self.q.run())
        self.assertEqual("open", self.gh.pulls[0]["state"])

    def test_changed_approval_stops_merge(self):
        def withdraw(*args):
            self.gh.read = Mock(side_effect=Blocked("Approval withdrawn"))
        self.gh.wait_for_ci = withdraw
        self.assertIn("blocked", self.q.run())
        self.assertEqual("open", self.gh.pulls[0]["state"])

    def test_lost_merge_reply(self):
        merge = self.gh.merge
        def lost(*args):
            merge(*args)
            raise RuntimeError("offline")
        self.gh.merge = lost
        with self.assertRaises(RuntimeError):
            self.q.run()
        self.gh.read = Mock(side_effect=AssertionError("issue already closed"))
        self.assertIn("merged", self.q.run())

    def test_crash_after_push_or_pr(self):
        publish = self.gh.publish
        self.gh.publish = Mock(side_effect=RuntimeError("github offline"))
        with self.assertRaises(RuntimeError):
            self.q.run()
        self.assertTrue(git(self.q.repo, "ls-remote", "origin", "refs/heads/agent/*"))
        self.q.worker = Mock(side_effect=AssertionError("unexpected AI restart"))
        def lost_reply(*args):
            publish(*args)
            raise RuntimeError("interrupted")
        self.gh.publish = lost_reply
        with self.assertRaises(RuntimeError):
            self.q.run()
        self.assertIn("merged", self.q.run())
        self.assertEqual(len(self.gh.pulls), 1)
        self.q.worker.assert_not_called()
