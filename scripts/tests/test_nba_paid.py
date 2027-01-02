import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.research.nba import paid


class PaidTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.out = Path(folder.name)
        self.batch = dict(subjects=[dict(id=i) for i in range(20)],
                          candidates=[dict(athleteId=i, category="jersey", index=i,
                                           text="NBA · Boston Celtics · #0") for i in range(20)])

    @patch.object(paid, "send")
    def test_cap_and_resume(self, send):
        send.return_value = dict(model=paid.MODEL, usage=dict(input_tokens=500, output_tokens=300),
                                 content=[dict(type="text", text="bad JSON")])
        state = paid.run(self.batch, self.out, 2, "fake")
        self.assertEqual(state["spentMicros"], 12000)
        self.assertEqual(send.call_count, 2)
        paid.run(self.batch, self.out, 25, "fake")
        self.assertEqual(send.call_count, 2)

    @patch.object(paid, "send")
    def test_hold_survives_timeout(self, send):
        send.side_effect = TimeoutError()
        with self.assertRaises(TimeoutError):
            paid.run(self.batch, self.out, 25, "fake")
        with self.assertRaises(RuntimeError):
            paid.run(self.batch, self.out, 25, "fake")
        self.assertEqual(send.call_count, 1)

    @patch.object(paid, "send")
    def test_missing_usage_stops(self, send):
        send.return_value = {}
        with self.assertRaises(KeyError):
            paid.run(self.batch, self.out, 25, "fake")
        self.assertEqual(send.call_count, 1)

    def test_upper_limit(self):
        with self.assertRaises(ValueError):
            paid.run(self.batch, self.out, 26, "fake")
