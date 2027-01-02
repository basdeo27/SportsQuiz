import unittest

from scripts.research.nhl.creative import assess, jobs, TOPICS
from scripts.research.creative_review import page


class CreativeNhlTests(unittest.TestCase):
    def setUp(self):
        self.fact = dict(category="story", summary="He wrote a book with a reporter in 1990.",
                         excerpt="A reporter coauthored the autobiography in 1990.")

    def check_story(self, text):
        return assess(dict(templates={"story1": text}), "story1", self.fact, "Example Person", ["Ace"], [])["flags"]

    def test_summary_overlap_is_separate(self):
        flags = self.check_story(self.fact["summary"])
        self.assertIn("Prompt wording overlap", flags)
        self.assertNotIn("Source wording overlap", flags)
        self.assertIn("Source wording overlap", self.check_story(self.fact["excerpt"]))

    def test_alias_and_quantity(self):
        flags = self.check_story("Ace spent over 1990 dollars")
        self.assertIn("Verify quantity qualifier", flags)
        self.assertIn("Possible answer disclosure", flags)

    def test_private_passages_omitted_from_batches(self):
        facts = {"story1": self.fact, "image1": dict(self.fact, category="image")}
        for _, _, prompt, schema in jobs({"nhl_001": dict(facts=facts)}):
            self.assertNotIn(self.fact["excerpt"], prompt)
            self.assertIn(self.fact["summary"], prompt)
            self.assertEqual(len(schema["required"]), 1)

    def test_pilot_size(self):
        self.assertEqual(len(TOPICS.read_text().splitlines()), 50)

    def test_title(self):
        html = page(dict(league="NHL", model="Qwen", paidModel="Claude", paidCost=0, candidates=[]))
        self.assertIn("NHL creative review", html)
