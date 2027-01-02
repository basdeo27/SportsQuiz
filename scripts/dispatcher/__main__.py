"""Run from the repository root with python3 -m scripts.dispatcher."""
import argparse
import os
from pathlib import Path
import re
import subprocess
import sys

from .demo import demo
from .queue import Queue, git
from .usage import Usage
from .tickets import Blocked, GitHub


def main():
    parser = argparse.ArgumentParser(description="Process at most one approved GitHub ticket. Default is read-only.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check-issue", type=int, metavar="NUMBER", help="Validate an open issue before approval")
    mode.add_argument("--queue", action="store_true", help="Show open issues and queue label decisions")
    mode.add_argument("--usage", action="store_true", help="Show local per-ticket token history")
    mode.add_argument("--mock", action="store_true", help="Run an entirely offline disposable demo")
    mode.add_argument("--dry-run", action="store_true", help="Check eligibility without writing to GitHub")
    mode.add_argument("--setup-labels", action="store_true", help="Create missing agent labels only")
    mode.add_argument("--run", action="store_true", help="Run Codex, publish a PR and squash merge after CI passes")
    parser.add_argument("--approver", help="Trusted maintainer's GitHub login")
    parser.add_argument("--retry-now", action="store_true", help="Retry a waiting ticket after quota replenishment")
    parser.add_argument("--resume-checks", type=int, metavar="NUMBER", help="Recheck blocked staged work without Codex")
    parser.add_argument("--evidence", type=Path, help="Reviewed evidence JSON for legacy blocked work")
    args = parser.parse_args()
    if args.resume_checks is not None and (not args.run or args.resume_checks < 1 or args.retry_now):
        parser.error("--resume-checks requires --run and a positive issue number without --retry-now")
    if args.evidence and not args.resume_checks:
        parser.error("--evidence requires --resume-checks")
    os.umask(0o077)
    if args.retry_now and not args.run:
        parser.error("--retry-now requires --run")
    if args.mock:
        demo()
        return
    if args.check_issue is not None and args.check_issue < 1:
        parser.error("Expected a positive issue number")
    if not args.queue and not args.usage and (not args.check_issue or args.approver) and not re.fullmatch("[A-Za-z0-9-]+", args.approver or ""):
        parser.error("Supply --approver GITHUB_LOGIN")
    root = Path(git(Path.cwd(), "rev-parse", "--show-toplevel")).resolve()
    url = git(root, "remote", "get-url", "origin")
    match = re.fullmatch(r"(?:git@github.com:|https://github.com/)([\w.-]+/[\w.-]+?)(?:\.git)?", url)
    if not match or git(root, "remote", "get-url", "--push", "--all", "origin") != url:
        parser.error("Expected one matching GitHub origin for fetch and push")
    repo = match[1]
    directory = Path.home() / ".local/state/sports-quiz-dispatcher" / repo.lower()
    if args.usage:
        print(Usage(directory).history())
        return
    github = GitHub(repo, args.approver or "")
    if args.queue:
        if not args.approver:
            github.approver = subprocess.check_output(
                ["gh", "api", "--hostname", "github.com", "user", "--jq", ".login"],
                text=True, timeout=60).strip().lower()
        print(f"Trusted author: {github.approver}")
        print(github.queue_summary())
        return
    if args.check_issue:
        try:
            if args.approver:
                ticket = github.read(args.check_issue)
                ticket.parse()
                print(f"{repo}#{ticket.number} format and approval verified for {github.approver}.")
            else:
                print(github.preview(args.check_issue))
        except Blocked as exc:
            parser.error(str(exc))
        return
    if args.setup_labels:
        github.setup()
        print("Queue labels configured")
        return
    message = Queue(root, directory, github).run(dry=not args.run, retry=args.retry_now,
                                                  resume=args.resume_checks, evidence=args.evidence)
    if message == "Queue empty":
        message = f"No eligible tickets in {repo}. Run python3 -B -m scripts.dispatcher --queue to inspect labels and dependencies."
    print(message)
    return 2 if " blocked:" in message or " ineligible:" in message else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Blocked as error:
        print(f"Recovery stopped: {error}", file=sys.stderr)
        sys.exit(2)
    except (OSError, RuntimeError, subprocess.SubprocessError, ValueError, KeyError) as error:
        print(str(error) if isinstance(error, RuntimeError) else
              f"Dispatcher stopped ({type(error).__name__}). Check configuration and retry.", file=sys.stderr)
        sys.exit(1)
