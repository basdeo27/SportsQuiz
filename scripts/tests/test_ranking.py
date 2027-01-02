import unittest
from random import Random

from scripts.research.ranking import rank_passages
from scripts.tests.test_classify import fixture


class RankingTests(unittest.TestCase):
    def test_copies_and_paraphrases(self):
        snapshot = fixture("made his debut in 2001.")
        original = snapshot["passages"][0]
        for name, text in [("copy", original["text"]), ("report", "Jordan Smith debuted in 2001.")]:
            source = dict(sourceId=name, sha256=name, url=f"https://{name}.example/article")
            snapshot["sources"].append(dict(source, sourceType="profile"))
            snapshot["passages"].append(dict(original, **source, text=text))
        candidate, = rank_passages(snapshot)
        self.assertEqual(len(candidate["evidenceIds"]), 3)
        self.assertIn("additional reports 1", candidate["selectionReason"])

    def test_social_copy_cannot_supply_support(self):
        snapshot = fixture("wore jersey number 23 in 2001.")
        post = fixture("posted a photo wearing jersey 23 in 2001.", source="social")
        for row in post["sources"] + post["passages"]:
            row.update(sourceId="post", sha256="post", url="https://social.example/post")
        self.assertEqual(rank_passages(post), [])
        snapshot["sources"].extend(post["sources"])
        snapshot["passages"].extend(post["passages"])
        candidate, = rank_passages(snapshot)
        self.assertEqual(candidate["sourceType"], "interview")
        self.assertEqual(len(candidate["evidenceIds"]), 2)
        self.assertIn("additional reports 0", candidate["selectionReason"])

    def test_diversity_and_stable_ties(self):
        snapshot = fixture("scored 30 points in 2001.", "scored 42 points in 2002.",
                           "wore jersey 11 in 1995.")
        expected = rank_passages(snapshot, limit=2)
        self.assertEqual(len(expected), 2)
        self.assertEqual({tuple(c["categories"]) for c in expected}, {("visual",), ("event",)})
        self.assertTrue(all("new eras" in c["selectionReason"] for c in expected))
        Random(42).shuffle(snapshot["passages"])
        self.assertEqual(rank_passages(snapshot, limit=2), expected)

    def test_opposing_reports_do_not_corroborate(self):
        snapshot = fixture("scored 30 points in 2001.", "did not score 30 points in 2001.")
        self.assertEqual(rank_passages(snapshot), [])

    def test_no_filler_or_conflicts(self):
        snapshot = fixture("was born in 1990.", "was born in 1991.",
                           "said “He is the best player ever.”",
                           "might have scored 40 points in 2009.", "was drafted in 2010.")
        candidate, = rank_passages(snapshot, limit=10)
        self.assertIn("drafted", candidate["selectionReason"])
        self.assertEqual(rank_passages(snapshot, limit=0), [])
