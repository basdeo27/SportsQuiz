"""Issue contract and GitHub boundary. Ticket content is data, never a command."""
from dataclasses import dataclass
from graphlib import CycleError, TopologicalSorter
from hashlib import sha256
import json
from pathlib import PurePosixPath
import re
import subprocess
import time

LABELS = {"ready": "0e8a16", "running": "1d76db", "waiting": "fbca04",
          "blocked": "b60205", "review": "5319e7"}
FIELDS = ["Outcome", "Scope", "Allowed files", "Acceptance criteria", "Verification"]


class Blocked(Exception):
    pass


class DependencyPending(Blocked):
    pass


def require(condition, reason):
    if not condition:
        raise Blocked(reason)


def allowed(path):
    p = PurePosixPath(path)
    if not re.fullmatch(r'[a-zA-Z0-9_/-][a-zA-Z0-9_./-]*', path) or str(p) != path:
        return False
    if p.is_absolute() or any(part.startswith('.') for part in p.parts):
        return False
    if path == "README.md" or path.startswith("docs/") and p.suffix == ".md":
        return True
    return (path.startswith(("frontend/src/", "frontend/tests/")) and
            p.suffix in {".tsx", ".ts", ".css", ".mjs"} or
            path.startswith(("src/main/kotlin/", "src/test/kotlin/")) and p.suffix == ".kt" or
            path.startswith(("scripts/research/", "scripts/tests/")) and p.suffix == ".py")


@dataclass(frozen=True)
class Ticket:
    number: int
    title: str
    body: str
    approval: str

    @property
    def digest(self):
        return sha256(json.dumps([self.title, self.body, self.approval]).encode()).hexdigest()

    @property
    def branch(self):
        return f"agent/issue-{self.number}"

    def parse(self):
        title = self.title.strip()
        require(title and title.casefold() != "[agent]", "Provide a descriptive issue title")
        parts = re.split(r"^### (.+?) *$", self.body.replace("\r", ""), flags=re.M)
        require(not parts[0].strip() and parts[1::2] in (FIELDS, FIELDS + ["Context"]),
                "Use the agent form headings in order")
        values = dict(zip(parts[1::2], (v.strip() for v in parts[2::2])))
        require(all(values[k] and values[k] != "_No response_" for k in FIELDS), "Missing required field")
        files = [x.strip().removeprefix("- ").strip() for x in values["Allowed files"].splitlines() if x.strip()]
        require(0 < len(files) <= 25 and all(map(allowed, files)), "Invalid or restricted file list")
        criteria = [x.strip() for x in values["Acceptance criteria"].splitlines() if x.strip()]
        require(criteria and all(re.fullmatch(r"[-*] +(\[ \] +)?\S.*", x) and x[2:].strip() != "[ ]"
                                 for x in criteria), "Expected one bullet per criterion")
        return set(files), criteria


class GitHub:
    def __init__(self, repo, approver):
        self.repo = repo
        self.approver = approver.lower()
        self.base = "repos/" + repo

    def api(self, path, method="GET", data=None, pages=False):
        args = ["gh", "api", "--hostname", "github.com", "--method", method, self.base + path]
        if pages:
            args.extend(["--paginate", "--slurp"])
        if data is not None:
            args.extend(["--input", "-"])
        output = subprocess.run(args, input=json.dumps(data) if data is not None else "",
                                text=True, capture_output=True, timeout=60)
        if output.returncode:
            raise RuntimeError("GitHub request failed. Check gh authentication and repository permissions.")
        result = json.loads(output.stdout or "null")
        return [item for page in result for item in page] if pages else result

    def setup(self):
        current = {x["name"] for x in self.api("/labels?per_page=100", pages=True)}
        for name, color in LABELS.items():
            if "agent:" + name not in current:
                self.api("/labels", "POST", dict(name="agent:" + name, color=color))

    def preview(self, number):
        item = self.api(f"/issues/{number}")
        require("pull_request" not in item and item["state"] == "open", "Expected an open issue")
        ticket = Ticket(number, item["title"], item["body"] or "", "")
        files, criteria = ticket.parse()
        return (f"#{number} valid format: {len(files)} allowed files, {len(criteria)} criteria, "
                f"{ticket.branch}. Approval not checked.")

    def trusted_task(self, author, title):
        return bool(self.approver and (author or {}).get("login", "").lower() == self.approver
                    and (title or "").startswith("[Agent] "))

    def queue_reason(self, issue):
        labels = {x["name"] for x in issue["labels"]}
        active = labels & {"agent:running", "agent:waiting"}
        if active:
            return "active " + ", ".join(sorted(active))
        excluded = labels & {"agent:review", "agent:blocked"}
        if excluded:
            return "skipped " + ", ".join(sorted(excluded))
        if "agent:ready" not in labels:
            if not self.trusted_task(issue.get("user"), issue.get("title")):
                return "missing agent:ready"
        try:
            Ticket(issue["number"], issue["title"], issue.get("body") or "", "").parse()
        except Blocked as exc:
            return f"skipped invalid task ({exc})"
        return None

    def dependencies(self, issue):
        number = issue["number"]
        summary = issue.get("issue_dependencies_summary") or {}
        total = summary.get("total_blocked_by")
        opened = summary.get("blocked_by")
        if type(total) is not int or type(opened) is not int or not 0 <= opened <= total:
            raise RuntimeError(f"#{number} missing dependency count or inconsistent summary. Cannot verify prerequisites.")
        if not total:
            return {}
        items = self.api(f"/issues/{number}/dependencies/blocked_by?per_page=100", pages=True)
        blockers = {}
        seen = set()
        for item in items:
            repo = item["repository_url"].removeprefix("https://api.github.com/repos/")
            prefix = "" if repo.lower() == self.repo.lower() else repo
            ref = f'{prefix}#{item["number"]}'
            seen.add(ref)
            if item["state"] == "open":
                blockers[ref] = "open"
            elif item["state"] != "closed" or item.get("state_reason") != "completed":
                blockers[ref] = (item.get("state_reason") or "unverified").replace("_", " ")
        if len(seen) != total or len(items) != total:
            raise RuntimeError(f"#{number} incomplete dependency list. Check access and retry.")
        return blockers

    @staticmethod
    def dependency_reason(blockers):
        waiting = [ref for ref, reason in blockers.items() if reason == "open"]
        review = [f"{ref} ({reason})" for ref, reason in blockers.items() if reason != "open"]
        reasons = []
        if waiting:
            reasons.append("waiting for " + ", ".join(waiting))
        if review:
            reasons.append("review required for " + ", ".join(review))
        return " / ".join(reasons)

    def check_dependencies(self, number):
        # Re-read after approval checks. Queue snapshots can go stale during work or CI.
        issue = self.api(f"/issues/{number}")
        require(issue["number"] == number and issue["state"] == "open", "Issue no longer open")
        reason = self.dependency_reason(self.dependencies(issue))
        if reason:
            raise DependencyPending(f"#{number} {reason}")

    def open_issues(self):
        items = self.api("/issues?state=open&sort=created&direction=asc&per_page=100", pages=True)
        return [item for item in items if "pull_request" not in item]

    def queue_summary(self):
        issues = self.open_issues()
        graph = {}
        reasons = {}
        for issue in issues:
            ref = f'#{issue["number"]}'
            blockers = self.dependencies(issue)
            graph[ref] = [dep for dep, state in blockers.items() if state == "open" and dep.startswith("#")]
            reasons[ref] = self.queue_reason(issue) or self.dependency_reason(blockers)
        rows = []
        queued = waiting = 0
        for ref, reason in reasons.items():
            if not reason:
                queued += 1
                reason = "queued (approval rechecked before execution)"
            elif reason.startswith(("waiting for", "review required")):
                waiting += 1
            rows.append(f"{ref} {reason}")
        try:
            TopologicalSorter(graph).prepare()
        except CycleError as exc:
            rows.append("Dependency cycle: " + " -> ".join(reversed(exc.args[1])))
        rows.append(f"Queued: {queued} / Dependency holds: {waiting}")
        return self.repo + "\n" + "\n".join(rows)

    def ready(self):
        issues = self.open_issues()
        result = []
        for issue in issues:
            labels = {x["name"] for x in issue["labels"]}
            if labels.intersection({"agent:running", "agent:waiting"}):
                raise RuntimeError("Orphaned active ticket. Reconcile its journal before continuing.")
            if self.queue_reason(issue) is not None:
                continue
            # Most polls only need one listing. Open blockers always prevent selection.
            if (issue.get("issue_dependencies_summary") or {}).get("blocked_by"):
                continue
            if not self.dependencies(issue):
                result.append(issue["number"])
        return result

    def read(self, number):
        # GraphQL lastEditedAt tracks content edits separately from label changes.
        owner, name = self.repo.split("/")
        query = """query($owner:String!, $repo:String!, $n:Int!) {
          repository(owner:$owner,name:$repo) { issue(number:$n) {
            state title body author{login} editor{login} lastEditedAt labels(first:100){nodes{name} pageInfo{hasNextPage}}
          } } }"""
        result = subprocess.run(["gh", "api", "--hostname", "github.com", "graphql", "--input", "-"],
                                input=json.dumps(dict(query=query, variables=dict(owner=owner, repo=name, n=number))),
                                text=True, capture_output=True, timeout=60, check=True)
        item = json.loads(result.stdout)["data"]["repository"]["issue"]
        require(item and item["state"] == "OPEN" and not item["labels"]["pageInfo"]["hasNextPage"],
                "Issue closed or labels unverifiable")
        labels = {x["name"] for x in item["labels"]["nodes"]}
        location = f"{self.repo}#{number} labels: {json.dumps(sorted(labels))}."
        if "agent:review" in labels:
            raise Blocked(f"{location} Already marked for review. Check the existing PR before retrying.")
        automatic = "agent:ready" not in labels and self.trusted_task(item.get("author"), item["title"])
        actions = []
        if "agent:blocked" in labels:
            actions.append("remove agent:blocked")
        if not automatic and "agent:ready" not in labels:
            actions.append(f"have {self.approver} apply agent:ready")
        if actions:
            raise Blocked(f"{location} To resume, " + " and ".join(actions) + ".")
        events = self.api(f"/issues/{number}/events?per_page=100", pages=True)
        if automatic:
            require(not item["lastEditedAt"] or
                    (item.get("editor") or {}).get("login", "").lower() == self.approver,
                    "Unverified editor. Explicit approval required")
            for e in events:
                if e["event"] == "renamed":
                    require((e.get("actor") or {}).get("login", "").lower() == self.approver,
                            "Untrusted rename. Explicit approval required")
                require(e["event"] != "reopened" and not (
                    e["event"] == "unlabeled" and e["label"]["name"] == "agent:ready"),
                    "Reopened ticket or withdrawn approval. Explicit approval required")
            self.check_permission()
            self.check_dependencies(number)
            ticket = Ticket(number, item["title"], item["body"] or "",
                            f"author-{self.approver}-{item['lastEditedAt']}")
            ticket.parse()
            return ticket
        approvals = [x for x in events if x["event"] == "labeled" and x["label"]["name"] == "agent:ready"]
        require(approvals, "Missing approval history")
        event = approvals[-1]
        require(not any(e["event"] in {"renamed", "reopened"} and e["created_at"] >= event["created_at"]
                        for e in events), "Reapprove after renaming or reopening")
        actor = (event.get("actor") or {}).get("login", "").lower()
        require(actor == self.approver,
                f"{location} Last approval by {actor or 'unknown'}. Have {self.approver} reapply agent:ready.")
        require(not item["lastEditedAt"] or item["lastEditedAt"] < event["created_at"],
                f"{location} Have {self.approver} reapply agent:ready after editing.")
        self.check_permission()
        self.check_dependencies(number)
        return Ticket(number, item["title"], item["body"], str(event["id"]))

    def check_permission(self):
        permission = self.api(f"/collaborators/{self.approver}/permission")["permission"]
        require(permission in {"admin", "write", "maintain"}, "Approver lacks write access")

    def status(self, number, state):
        # Keep the maintainer's ready label during execution. Never restore withdrawn approval.
        path = f"/issues/{number}/labels"
        labels = {x["name"] for x in self.api(path + "?per_page=100", pages=True)}
        target = "agent:" + state
        if state != "merged" and target not in labels:
            self.api(path, "POST", {"labels": [target]})
        for other in LABELS:
            if other in {"ready", "blocked", "review"} and state in {"running", "waiting"}:
                continue
            if other != state and "agent:" + other in labels:
                self.api(path + "/agent%3A" + other, "DELETE")

    def prs(self, ticket):
        owner = self.repo.split("/")[0]
        return self.api(f"/pulls?state=all&head={owner}:{ticket.branch}&base=main")

    def publish(self, ticket, report):
        return self.api("/pulls", "POST", dict(base="main", head=ticket.branch,
                 title=ticket.title, body=f"Closes #{ticket.number}\n\n{report}"))

    def merged(self, number, sha):
        pr = self.api(f"/pulls/{number}")
        return pr["merged"] and pr["head"]["sha"] == sha and pr["base"]["ref"] == "main"

    def wait_for_ci(self, number, ticket, sha):
        fields = "state,isDraft,isCrossRepository,baseRefName,headRefName,headRefOid,mergeStateStatus,statusCheckRollup"
        deadline = time.monotonic() + 1200
        while True:
            result = subprocess.run(
                ["gh", "pr", "view", str(number), "--repo", self.repo, "--json", fields],
                text=True, capture_output=True, check=True, timeout=60)
            pr = json.loads(result.stdout)
            require(pr["state"] == "OPEN" and not pr["isDraft"] and not pr["isCrossRepository"]
                    and pr["baseRefName"] == "main" and pr["headRefName"] == ticket.branch
                    and pr["headRefOid"] == sha, "PR changed. Automatic merge stopped")
            checks = pr["statusCheckRollup"] or []
            tests = [c for c in checks if c.get("workflowName") == "CI" and c.get("name") == "test"]
            def outcome(check):
                return check.get("conclusion") or check.get("state") or "PENDING"
            if any(outcome(c) in {"FAILURE", "ERROR", "CANCELLED", "TIMED_OUT", "ACTION_REQUIRED"}
                   for c in checks):
                return "CI failed or was cancelled"
            if pr["mergeStateStatus"] in {"DIRTY", "BEHIND", "DRAFT"}:
                return "Branch needs attention"
            if (tests and all(outcome(c) == "SUCCESS" for c in tests)
                    and all(outcome(c) in {"SUCCESS", "SKIPPED", "NEUTRAL"} for c in checks)
                    and pr["mergeStateStatus"] == "CLEAN"):
                return None
            if time.monotonic() >= deadline:
                return "CI or repository requirements still pending after 20 minutes"
            time.sleep(15)

    def merge(self, number, sha):
        result = self.api(f"/pulls/{number}/merge", "PUT", dict(sha=sha, merge_method="squash"))
        require(result["merged"], "GitHub declined the merge")
