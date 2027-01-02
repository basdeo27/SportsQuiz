"""Offline harness using a disposable bare origin with actual Git operations."""
from pathlib import Path
from tempfile import TemporaryDirectory

from .queue import Queue, git
from .tickets import Ticket
from .worker import Pause

BODY = """### Outcome
Document frontend testing.
### Scope
Documentation only.
### Allowed files
README.md
### Acceptance criteria
- Include the frontend test command.
### Verification
Confirm the README contains the command.
"""


class LocalIssues:
    def __init__(self, repo):
        self.repo = repo
        self.ticket = Ticket(1, "[Agent] Document frontend tests", BODY, "mock-approval")
        self.state = "ready"
        self.pulls = []

    def ready(self):
        return [1] if self.state == "ready" else []

    def read(self, number):
        return self.ticket

    def status(self, number, state):
        self.state = state

    def prs(self, ticket):
        return self.pulls

    def publish(self, ticket, report):
        sha = git(self.repo, "ls-remote", "origin", "refs/heads/" + ticket.branch).split()[0]
        self.pulls.append(dict(number=2, state="open", head=dict(sha=sha), body=report))
        return self.pulls[0]

    def wait_for_ci(self, number, ticket, sha):
        return None

    def merged(self, number, sha):
        return self.pulls[0]["state"] == "closed"

    def merge(self, number, sha):
        assert self.pulls[0]["head"]["sha"] == sha
        self.pulls[0]["state"] = "closed"


def mock_worker(tree, ticket):
    (tree / "README.md").write_text("# Mock project\n\nRun `cd frontend && npm test`.\n")
    return "Verified the README contains the frontend test command."


def fixture(root, worker=mock_worker):
    repo, origin = root / "repo", root / "origin.git"
    git(root, "init", "--bare", str(origin))
    git(root, "init", "-b", "main", str(repo))
    for key, value in [("user.name", "Dispatcher test"), ("user.email", "dispatcher@example.invalid"),
                       ("commit.gpgsign", "false")]:
        git(repo, "config", key, value)
    git(repo, "remote", "add", "origin", str(origin))
    (repo / "README.md").write_text("# Mock project\n")
    (repo / ".gitignore").write_text("/.worktrees/\n")
    git(repo, "add", "README.md", ".gitignore")
    git(repo, "commit", "-m", "Fixture")
    git(repo, "push", "origin", "main")
    return Queue(repo, root / "queue", LocalIssues(repo), worker)


def demo():
    with TemporaryDirectory() as folder:
        def interrupted(tree, ticket):
            (tree / "README.md").write_text("partial progress")
            raise Pause("quota")
        queue = fixture(Path(folder).resolve(), interrupted)
        print(queue.run(dry=True))
        print(queue.run(now=0))
        print(queue.run(now=60))
        queue.worker = mock_worker
        print(queue.run(now=3601))
        if len(queue.gh.pulls) != 1 or git(queue.repo, "status", "--porcelain"):
            raise RuntimeError("Offline simulation failed")
        print("Offline simulation passed. Temporary branch pushed locally, one simulated PR merged, main unchanged.")
