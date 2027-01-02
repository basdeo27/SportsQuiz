import unittest
from copy import deepcopy

from scripts.research.assemble import assemble
from scripts.research.creative_review import page
from scripts.research.quality import assess_quality
from scripts.tests.test_assemble import fixture


def review(*contents):
    rows = [dict(id=str(i), category=category, content=text, difficulty="hard",
                 evidence=dict(connection="José Vega ran the clinic", evidenceId="same"))
            for i, (category, text) in enumerate(contents)]
    batch = dict(athlete="José Vega", candidates=rows, aliases=["El Rayo"])
    return list(assess_quality(batch).values())


class QualityTest(unittest.TestCase):
    def test_identity(self):
        for text in ("Vega’s basketball clinic", "Jose-Clinic", "J.V.", "JV", "JV23", "El_Rayo",
                     "@another", "Show a nameplate", {"statLine": {"label": "José’s points"}}):
            with self.subTest(content=text):
                self.assertTrue(review(("image", text))[0]["flags"])

    def test_proper_nouns_and_private_context(self):
        for text in ("A clinic in Las Vegas", "Played at Madison Square Garden",
                     {"label": "Toronto Raptors", "private": "José Vega"}):
            self.assertFalse(review(("story", text))[0]["flags"])

    def test_repeated_and_distinct_events(self):
        rows = review(("story", "He won the 2019 title in Toronto."),
                      ("image", "Draw the 2019 championship win in Toronto."),
                      ("quote_by", "I won the 2020 championship in Toronto."),
                      ("moment", "Scored 30 points in Toronto in 2019."))
        self.assertEqual([["1"], ["0"], [], []], [r["repeatedWith"] for r in rows])

    def test_paraphrases(self):
        rows = review(("story", "Captured the 2019 title"),
                      ("image", "Illustrate the 2019 championship celebration"),
                      ("story", "Changed from No. 8 to No. 24"),
                      ("social", "Recreate the switch from 8 to 24"))
        self.assertEqual([["1"], ["0"], ["3"], ["2"]], [r["repeatedWith"] for r in rows])

    def test_numbers(self):
        rows = review(("story", "Switched from jersey 8 to 24"),
                      ("image", "Switched from uniform 24 to 8"),
                      ("social", "Switched from jersey 8 to 23"))
        self.assertFalse(any(r["flags"] for r in rows))

    def test_review_only(self):
        inputs = fixture()
        inputs["creative"]["candidates"][0]["text"] = "A true legend"
        inputs["social"]["brief"] = "El Rayo clinic"
        batch = assemble(**inputs)
        batch["candidates"][0]["decision"] = "rejected"
        original = deepcopy(batch)
        html = page(batch, dict(aliases=["El Rayo"]))
        self.assertIn("Generic praise", html)
        self.assertIn("Possible spoiler", html)
        self.assertIn("difficultyReason", html)
        self.assertIn("passage", html)
        self.assertEqual(original, batch)
        self.assertTrue(all(row["status"] == "review" for row in batch["candidates"]))
        self.assertFalse(any(r["aliasesChecked"] for r in assess_quality(batch).values()))
