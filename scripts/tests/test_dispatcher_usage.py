import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scripts.dispatcher.demo import fixture, mock_worker
from scripts.dispatcher.usage import Usage, counters
from scripts.dispatcher.worker import codex
from scripts.dispatcher.tickets import Blocked


def event(tokens=100, cached=80):
    return json.dumps(dict(type="turn.completed", usage=dict(
        input_tokens=tokens, cached_input_tokens=cached, output_tokens=10, reasoning_output_tokens=5)))


class UsageTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.log = Usage(self.root)

    def test_turns_and_privacy(self):
        line = json.dumps(dict(type="item.completed", item=dict(type="command_execution", command="SECRET")))
        self.log.start(1, ["README.md"])("\n".join(["warning", line, event(), event()]), True)
        self.assertIn("220 tokens reported (200 input including 160 cached, 20 output)", self.log.report(1))
        self.assertIn("commands 1", self.log.report(1))
        self.assertNotIn("SECRET", str(self.log.load(1)))
        for bad in ["", "[]", event(5, 6), event(-1), event(True)]:
            self.assertFalse(counters(bad)["complete"])

    def test_only_complete_similar_merged_tasks_set_baseline(self):
        for n in range(1, 10):
            self.log.start(n, ["a.kt" if n == 5 else "README.md"])(event(300 if n == 9 else 100), n != 6)
            self.log.status(n, "blocked" if n == 7 else "merged")
        self.assertIn("building baseline 4/5", self.log.report(8))
        self.assertIn("high total", self.log.report(9))
        self.assertIn("high uncached + output", self.log.report(9))
        self.assertIn("narrow file reads", self.log.history())

    def test_timeout_retry_and_check_recovery(self):
        q = fixture(self.root, codex)
        def simulate(args, cwd, prompt="", **kwargs):
            if "login" in args:
                return 0, "Logged in using ChatGPT"
            if len(q.usage.load(1)["attempts"]) == 1:
                raise subprocess.TimeoutExpired(args, 1, output=event().encode())
            mock_worker(cwd, q.gh.ticket)
            Path(args[args.index("-o")+1]).write_text(json.dumps(
                dict(status="done", evidence=["Updated README"], tests="Checked")))
            return 0, event()
        def fail(*args):
            raise Blocked("Required check failed: test")
        q.verify = fail
        with patch("scripts.dispatcher.worker.restricted", side_effect=simulate):
            self.assertIn("waiting", q.run(now=0))
            self.assertIn("blocked", q.run(retry=True))
            q.verify = lambda *args: ["passed"]
            self.assertIn("merged", q.run(resume=1))
        body = q.gh.pulls[0]["body"]
        for expected in ["220 tokens", "attempts 2", "incomplete usage", "retry"]:
            self.assertIn(expected, body)
        self.assertIn("#1 docs merged", q.usage.history())
