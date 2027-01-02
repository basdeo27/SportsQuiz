"""One local worker, one durable in-flight ticket, one attempt per invocation."""
import fcntl
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import time

from .tickets import Blocked, DependencyPending, require
from .usage import Usage
from .worker import Pause, checks, codex, format_report


def git(repo, *args):
    result = subprocess.run(["git", "-C", str(repo), "-c", "core.hooksPath=/dev/null", *args],
                            env={**os.environ, "GIT_TERMINAL_PROMPT": "0"}, text=True,
                            capture_output=True, timeout=180)
    if result.returncode:
        raise RuntimeError("Git operation failed: " + args[0] + ". Check local state, permissions and origin.")
    return result.stdout.rstrip("\n")


def diff(tree, base, files):
    """Inspect the complete non-ignored working diff, including new files."""
    paths = set()
    for args in [("diff", "--no-renames", "--name-only", "-z", base),
                 ("ls-files", "--others", "--exclude-standard", "-z")]:
        paths.update(filter(None, git(tree, *args).split("\0")))
    require(paths and paths <= files, "Empty diff or changes outside approved files")
    for path in paths:
        file = tree / path
        require(file.resolve() == file and file.is_file() and file.stat().st_size <= 500_000,
                "Deletion, link or oversized file requires human review")
        require(b"\0" not in file.read_bytes(), "Binary change requires human review")
    return sorted(paths)


class Queue:
    def __init__(self, repo, directory, github, worker=codex, verify=checks):
        self.repo, self.directory, self.gh = repo, directory, github
        self.worker, self.verify = worker, verify
        self.usage = Usage(directory)
        self.journal = directory / "current.json"

    def worktree(self, number):
        name = f"issue-{number}"
        tree = self.repo / ".worktrees" / name
        legacy = self.directory / name
        require(not tree.parent.is_symlink() and not tree.is_symlink(),
                "Worktree path must not be a symbolic link")
        if legacy.exists():
            require(not tree.exists(), "Duplicate worktrees. Reconcile both locations before continuing.")
            return legacy
        return tree

    def save(self, state):
        temp = self.journal.with_suffix(".tmp")
        temp.write_text(json.dumps(state))
        os.replace(temp, self.journal)

    def finish(self, state, status, reason):
        state.update(final=status, reason=reason)
        self.save(state)
        self.usage.status(state["number"], status)
        self.gh.status(state["number"], status)
        self.journal.replace(self.directory / f'{state["number"]}-{state["digest"][:12]}.json')
        return f'#{state["number"]} {status}: {reason}'

    def run(self, dry=False, retry=False, now=None, resume=None, evidence=None):
        if dry:
            # Preview the last atomic journal snapshot without creating a lock or state directory.
            return self.step(True, False, int(time.time()) if now is None else now)
        self.directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        with (self.directory / "lock").open("a") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                return "Another dispatcher is running"
            if resume is not None:
                self.recover(resume, evidence)
            return self.step(dry, retry, int(time.time()) if now is None else now)

    def recover(self, number, evidence):
        """Recheck staged work only. Never rerun the model or use another ticket."""
        require(not self.journal.exists(), "Resolve the current journal before recovering a blocked issue")
        archives = list(self.directory.glob(f"{number}-*.json"))
        require(archives, "No blocked verification found for this issue")
        previous = json.loads(max(archives, key=lambda path: path.stat().st_mtime_ns).read_text())
        require(previous.get("final") == "blocked" and previous.get("started")
                and previous.get("number") == number, "No resumable work for this issue")
        ticket = self.gh.read(number)
        files, criteria = ticket.parse()
        tree = self.worktree(number)
        base = previous["base"]
        require(tree.is_dir() and git(tree, "symbolic-ref", "HEAD") == "refs/heads/" + ticket.branch
                and git(tree, "rev-parse", "HEAD") == base, "Unexpected worktree or base commit")
        paths = diff(tree, base, files)
        require(not git(tree, "diff", "--name-only") and
                set(git(tree, "diff", "--cached", "--name-only", base).splitlines()) == set(paths),
                "Recovery requires the complete diff to be staged with no other changes")
        snapshot = git(tree, "write-tree")
        content = sha256(json.dumps([ticket.title, ticket.body]).encode()).hexdigest()
        if "pending" in previous:
            require(previous["snapshot"] == snapshot and previous["content"] == content,
                    "Staged changes or issue no longer match the saved evidence")
            report = previous["pending"]
        else:
            # Original dispatcher releases discarded evidence when the checks failed.
            require(evidence and previous["reason"].startswith("Required check failed:"),
                    "Legacy recovery requires reviewed evidence for the staged files")
            data = json.loads(Path(evidence).read_text())
            require(data["number"] == number and data["base"] == base and
                    data["index"] == git(tree, "ls-files", "--stage", "--", *paths).splitlines() and
                    data["criteria"] == criteria, "Evidence does not match the staged changes or criteria")
            report = format_report(data, criteria)
        self.save(dict(number=number, digest=ticket.digest, base=base, started=True,
                       pending=report, snapshot=snapshot, content=content))

    def step(self, dry, retry, now):
        state = json.loads(self.journal.read_text()) if self.journal.exists() else None
        if state:
            n = state["number"]
            if state.get("final"):
                return f"#{n} pending label update" if dry else self.finish(state, state["final"], state["reason"])
            if not dry and state.get("pr") and self.gh.merged(state["pr"], state["commit"]):
                return self.finish(state, "merged", "Confirmed previous merge")
            if not retry and (state.get("wait") == "balance" or state.get("until", 0) > now):
                return f'#{n} waiting ({state["wait"]})'
        else:
            ready = self.gh.ready()
            if not ready:
                return "Queue empty"
            n = ready[0]
        try:
            ticket = self.gh.read(n)
            if not state:
                state = dict(number=n, digest=ticket.digest)
            require(ticket.digest == state["digest"], "Approved revision changed")
            files, criteria = ticket.parse()
            if dry:
                return f"#{n} eligible: {len(files)} allowed files, {len(criteria)} criteria, {ticket.branch}"
            self.save(state)
            self.gh.status(n, "running")
            return self.execute(ticket, state, files)
        except Pause as exc:
            kind = str(exc)
            count = state.get("count", 0) + 1 if state.get("wait") == kind else 1
            if kind == "temporary" and count > 3:
                return self.finish(state, "blocked", "Temporary retry limit reached")
            delay = (300, 900, 3600)[count-1] if kind == "temporary" else min(6, 2**min(3, count-1))*3600
            until = exc.reset_at + 60 if exc.reset_at > now else now + delay
            state.update(wait=kind, until=until, count=count)
            self.save(state)
            self.usage.status(n, "waiting")
            self.gh.status(n, "waiting")
            return f"#{n} waiting ({kind})"
        except Blocked as exc:
            if isinstance(exc, DependencyPending) and not state:
                return str(exc)
            if dry:
                return f"#{n} ineligible: {exc}"
            return self.finish(state or dict(number=n, digest="unverified"), "blocked", str(exc))

    def complete_pr(self, ticket, state, pr):
        number, sha = pr["number"], state["commit"]
        require(state.get("pr", number) == number, "PR number changed")
        state["pr"] = number
        self.save(state)
        print(f"PR #{number} waiting for CI before automatic merge", flush=True)
        reason = self.gh.wait_for_ci(number, ticket, sha)
        if reason:
            return self.finish(state, "review", f"PR #{number} left open. {reason}")
        require(self.gh.read(ticket.number).digest == ticket.digest, "Approval changed before merge")
        self.gh.merge(number, sha)
        return self.finish(state, "merged", f"PR #{number} squash merged")

    def execute(self, ticket, state, files):
        n, branch = ticket.number, ticket.branch
        tree = self.worktree(n)
        ref = "refs/heads/" + branch
        def approved():
            require(self.gh.read(n).digest == ticket.digest, "Approval changed")
        def remote():
            return (git(self.repo, "ls-remote", "origin", ref).split() or [None])[0]
        prs = self.gh.prs(ticket)
        if prs:
            require(len(prs) == 1 and prs[0]["state"] == "open" and state.get("commit") and
                    prs[0]["head"]["sha"] == state["commit"], "Existing PR needs manual review")
            return self.complete_pr(ticket, state, prs[0])
        upstream = remote()
        require(not upstream or upstream == state.get("commit"), "Unexpected remote branch")
        if "base" not in state:
            require(not tree.exists() and not git(self.repo, "branch", "--list", branch),
                    "Worktree or branch already exists. Inspect before restarting.")
            git(self.repo, "fetch", "--no-tags", "origin", "refs/heads/main")
            state["base"] = git(self.repo, "rev-parse", "FETCH_HEAD")
            self.save(state)
        base = state["base"]
        if not tree.exists():
            require("started" not in state, "Missing previous worktree")
            tree.parent.mkdir(exist_ok=True)
            git(self.repo, "worktree", "add", "-b", branch, str(tree), base)
        def head():
            require(git(tree, "symbolic-ref", "HEAD") == ref and
                    Path(git(tree, "rev-parse", "--show-toplevel")).resolve() == tree,
                    "Unexpected worktree or branch")
            return git(tree, "rev-parse", "HEAD")
        if "report" not in state:
            require(head() == base, "Unexpected local commit")
            approved()
            state["started"] = True
            self.save(state)
            if "pending" not in state:
                try:
                    if self.worker is codex:
                        report = self.worker(tree, ticket, self.usage.start(n, files))
                    else:
                        report = self.worker(tree, ticket)
                except subprocess.TimeoutExpired:
                    raise Pause("temporary") from None
                require(head() == base, "Agent changed branch history")
                paths = diff(tree, base, files)
                git(tree, "add", "--", *paths)
                state.update(pending=report, snapshot=git(tree, "write-tree"),
                             content=sha256(json.dumps([ticket.title, ticket.body]).encode()).hexdigest())
                self.save(state)
            paths = diff(tree, base, files)
            snapshot = state["snapshot"]
            require(git(tree, "write-tree") == snapshot and not git(tree, "diff", "--name-only"),
                    "Staged changes no longer match the saved evidence")
            git(tree, "diff", "--cached", "--check", base)
            verified = self.verify(tree, paths)
            require(diff(tree, base, files) == paths and not git(tree, "diff", "--name-only")
                    and git(tree, "write-tree") == snapshot, "Verification changed the diff")
            state.update(report=state["pending"] + "\n\n### Dispatcher checks\n" + "\n".join(verified))
            self.save(state)
        approved()
        if head() == base:
            require(not state.get("commit") and git(tree, "write-tree") == state["snapshot"],
                    "Staged changes no longer match verification")
            git(tree, "commit", "-m", f"Implement approved issue #{n}")
        commit = head()
        require(git(tree, "show", "-s", "--format=%P", commit) == base and
                git(tree, "rev-parse", "HEAD^{tree}") == state["snapshot"] and
                state.get("commit", commit) == commit and not git(tree, "status", "--porcelain"),
                "Commit does not match verified changes")
        state["commit"] = commit
        self.save(state)
        if not upstream:
            approved()
            require(not remote(), "Branch appeared during execution")
            git(tree, "push", "origin", commit + ":" + ref)
        approved()
        require(remote() == commit, "Remote changed after publishing")
        return self.complete_pr(ticket, state, self.gh.publish(ticket, state["report"] + self.usage.report(n)))
