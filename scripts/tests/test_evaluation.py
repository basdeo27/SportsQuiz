import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.research import evaluation
from scripts.research.classify import classify_passages
from scripts.research.ranking import rank_classified


def fixture(stable_id):
    source = dict(sourceId="profile", sha256="abc", url="https://example.org/profile",
                  sourceType="profile")
    text = "Jordan Smith won the championship in 2019."
    passage = dict(source, stableId=stable_id, text=text, start=0, end=len(text))
    data = dict(schemaVersion=1, stableId=stable_id, sources=[source], passages=[passage], gaps=[])
    classified = classify_passages(data)
    data["rankedFacts"] = [dict(item, text=text) for item in rank_classified(data, classified)]
    return data


class EvaluationTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        (self.root / "dossiers").mkdir()

    def save(self, data):
        path = self.root / "dossiers" / (data["stableId"] + ".json")
        path.write_text(json.dumps(data))
        return path

    def test_ten_pilots_and_missing_denominators(self):
        self.assertEqual(len(evaluation.references()), 10)
        for key in ("nba_001", "nhl_005"):
            self.save(fixture(evaluation.PILOTS[key]))
        report = evaluation.evaluate(self.root)
        self.assertEqual(report["expected"], 10)
        self.assertEqual(report["evaluated"], 2)
        self.assertEqual(len(report["missing"]), 8)
        self.assertIn("Missing private fixture", report["missing"]["nba_002"])
        self.assertEqual(report["totals"]["topicCount"], 20)
        self.assertEqual(report["totals"]["claimCount"], 2)
        self.assertEqual(report["totals"]["reviewed"], 0)
        for stable_id in evaluation.PILOTS.values():
            self.save(fixture(stable_id))
        full = evaluation.evaluate(self.root)
        self.assertEqual(full["totals"]["topicCount"], 100)
        self.assertEqual(full["missing"], {})

    def test_answer_changes_leave_discovery_output_unchanged(self):
        path = self.save(fixture("nba:1966"))
        original = path.read_bytes()

        def run(anchor):
            answers = {"nba_001": {"story1": dict(anchor=anchor)}}
            with patch.object(evaluation, "references", return_value=answers):
                row = evaluation.evaluate(self.root)["athletes"]["nba_001"]
            self.assertEqual(path.read_bytes(), original)
            self.assertEqual(row["confirmed"], 0)
            claim, = row["claims"]
            self.assertIsNone(claim["relevantTopics"])
            return row["overlap"], (claim["text"], claim["evidence"])

        hits, first = run("WON the championship")
        misses, second = run("different answer")
        self.assertEqual((hits, misses), (1, 0))
        self.assertEqual(first, second)

    def test_supported_unique_topics_and_claim_denominators(self):
        data = fixture("nba:1966")
        fact, = data["rankedFacts"]
        data["rankedFacts"].extend([
            fact.copy(),
            dict(fact, evidenceId="missing", evidenceIds=[], text="Won a medal"),
            dict(fact, text="Won two medals"),
        ])
        topics = dict(story1=dict(anchor="championship"), story2=dict(anchor="title"),
                      image1=dict(anchor="medal"))
        row = evaluation.score(data, topics, {fact["evidenceId"]: ["story2"], "missing": ["image1"]})
        self.assertEqual(row["coveredTopics"], ["story2"])
        self.assertEqual(row["overlapTopics"], ["story1"])
        self.assertEqual((row["confirmed"], row["topicCount"]), (1, 3))
        self.assertEqual((row["duplicates"], row["unsupported"], row["claimCount"]), (1, 2, 4))
        self.assertEqual(row["claims"][0]["evidence"][0]["url"], data["sources"][0]["url"])
        self.assertEqual(row["claims"][2]["evidence"], [])

    def test_empty_and_stale_reviews(self):
        data = fixture("nhl:8447400")
        eid = data["rankedFacts"][0]["evidenceId"]
        topics = evaluation.references()["nhl_001"]
        self.assertEqual(evaluation.score(data, topics, {eid: []})["reviewed"], 1)
        with self.assertRaises(ValueError):
            evaluation.score(data, topics, {eid: ["unknown"]})
        data["rankedFacts"] = []
        with self.assertRaises(ValueError):
            evaluation.score(data, topics, {eid: []})
        row = evaluation.score(data, topics, {})
        self.assertEqual((row["topicCount"], row["claimCount"]), (10, 0))
