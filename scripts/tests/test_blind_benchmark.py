import unittest
from unittest.mock import patch

from scripts.research.blind_benchmark import review, run, select


class BlindBenchmarkTests(unittest.TestCase):
    def test_curated_names_and_ids(self):
        for identity in (("nba:1975", "Other Name"), ("nba:123", "Luka Doncic"),
                         ("nhl:1234567", "Chris Pronger"), ("nhl:8471675", "Other Name"),
                         ("nhl:1234567", "Alex Ovechkin")):
            with self.subTest(identity=identity), self.assertRaises(ValueError):
                select([(*identity, "test")])

    def test_missing_evidence(self):
        dossier = dict(stableId="nba:592", sources=[], passages=[], gaps=[],
                       failures=[], rankedFacts=[])
        empty = review(dossier)
        self.assertIsNone(empty["traceability"])
        self.assertIn("No ranked evidence", empty["gaps"])
        fact = dict(text="A claim", evidenceId="missing", evidenceIds=[])
        dossier["rankedFacts"] = [fact, dict(fact, text="A  CLAIM")]
        row = review(dossier)
        self.assertEqual(row["traceability"], 0)
        self.assertEqual(row["duplicates"], 1)
        self.assertIn("Unsupported ranked evidence", row["gaps"])

    @patch("scripts.research.sources.urlopen", side_effect=AssertionError("Network access"))
    def test_fixture_report(self, network):
        report = run()
        network.assert_not_called()
        rows = report["athletes"]
        self.assertEqual({key.split(":")[0] for key in rows}, {"nba", "nhl"})
        self.assertTrue({"goalie", "retired"} <= {row["cohort"] for row in rows.values()})
        self.assertTrue(all("references" in row["gaps"] for row in rows.values()))
        totals = report["totals"]
        self.assertEqual(totals["collected"], 6)
        self.assertEqual(totals["supported"], 4)
        self.assertEqual(totals["repeatedPassages"], 1)
        self.assertEqual(totals["duplicates"], 0)
        self.assertGreaterEqual(totals["seconds"], 0)
        self.assertEqual(totals["providerCalls"], 0)
        self.assertEqual(totals["costUsd"], 0)
        self.assertFalse(report["approved"])
        self.assertEqual(report["recommendation"], "revise")
