import hashlib
import unittest

from scripts.research.nba import creative
from scripts.research.nba.creative_compare import prompts
from scripts.research.creative_review import page
from scripts.research.sources import encode


class ComparisonTests(unittest.TestCase):
    def test_changed_prompts_are_blocked_before_billing(self):
        subjects = {}
        for i in range(5):
            facts = {k: dict(category=k, excerpt=str(i)) for k in ("story", "image")}
            keys = {k: hashlib.sha256(encode([creative.MODEL, *creative.request(facts, k)])).hexdigest()
                    for k in facts}
            subjects[i] = dict(facts=facts, requests=keys)
        self.assertEqual(len(prompts(subjects)), 10)
        subjects[0]["facts"]["story"]["excerpt"] = "changed"
        with self.assertRaises(ValueError):
            prompts(subjects)

    def test_paid_flag_marks_pair_and_escapes_text(self):
        row = dict(athlete="Example", category="image", text="A radio", flags=[], status="review",
                   evidence=dict(excerpt="Private evidence", source=dict(url="https://example.org")),
                   sonnet=dict(text="<b>Example</b>", flags=["Possible answer disclosure"]))
        html = page(dict(model="local", paidModel="sonnet", paidCost=.05, candidates=[row]))
        self.assertIn('data-state="flagged"', html)
        self.assertIn("&lt;b&gt;Example", html)
        self.assertIn("Qwen flags 0 · Claude flags 1", html)
