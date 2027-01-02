import unittest
from unittest.mock import patch

from scripts.research.dossier import build_dossier
from scripts.research.moments import rank_moments
from scripts.tests import test_dossier
from scripts.tests.test_dossier import NAME


class MomentTests(unittest.TestCase):
    def setUp(self):
        self.data = dict(identity=dict(canonical_name=NAME, aliases=[]), passages=[], leads=[])
        self.reviews = []

    def add(self, day, stage="early", competition="League", action="scored", extra=""):
        key = str(len(self.reviews))
        review = dict(evidenceId=key, date=f"2024-01-{day:02}", opponent="Canada",
                      competition=competition, careerStage=stage, decisiveAction=action)
        text = f"{NAME} {action} against Canada in the {competition} on {review['date']}. {extra}"
        self.data["passages"].append(dict(text=text, url="fixture/" + key))
        self.data["leads"].append(dict(evidenceId=key, claimType="reported"))
        self.reviews.append(review)
        return review

    def test_overtime_without_recording(self):
        review = self.add(1, action="scored in overtime",
                          extra="Game clock: 02:14. Audio unavailable.")
        review.update(gameClock="02:14", recordingOffset="02:14")
        moment, = rank_moments(self.data, self.reviews)
        self.assertEqual(moment["gameClock"], "02:14")
        self.assertIsNone(moment["recordingOffset"])
        self.assertEqual(moment["audioStatus"], "lead")
        self.assertTrue(moment["soundCue"].startswith("Listen"))
        self.assertEqual(moment["source"], "fixture/0")

    def test_international_broadcast(self):
        review = self.add(2, "late", "Olympic final", "saved a penalty",
                          "Recording offset: 1:03:40. Smith saves!")
        review.update(recordingOffset="1:03:40", soundCue="Smith saves!")
        moment, = rank_moments(self.data, self.reviews)
        self.assertEqual(moment["recordingOffset"], "1:03:40")
        self.assertIsNone(moment["gameClock"])
        self.assertEqual(moment["spoilerRisk"], "high")
        for field in ("competition", "date", "opponent", "decisiveAction", "soundCue"):
            self.assertEqual(moment[field], review[field])

    def test_priority_diversity_duplicates_and_limit(self):
        for day in range(1, 8):
            self.add(day)
        self.add(1, competition="League finals", action="scored the winner")
        self.add(8, "late")
        moments = rank_moments(self.data, self.reviews)
        self.assertEqual(len(set(m["date"] for m in moments)), 5)
        self.assertEqual(len(moments), 5)
        self.assertEqual(moments[0]["competition"], "League finals")
        self.assertEqual(moments[1]["careerStage"], "late")

    def test_reject_unsupported_details(self):
        self.add(1)["opponent"] = "France"
        self.add(2)["evidenceId"] = "missing"
        self.add(3)
        self.data["leads"][-1]["claimType"] = "unverified"
        self.assertEqual(rank_moments(self.data, self.reviews), [])

    def test_dossier_replay(self):
        review = self.add(1, action="scored the winner")
        fixture = test_dossier.DossierTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        page = self.data["passages"][0]["text"] + "</p><p>Game clock: 00:05."
        review.update(gameClock="00:05", recordingOffset="00:05")
        with patch("scripts.tests.test_dossier.FACT", page), \
                patch("scripts.research.sources.time.sleep"):
            original = fixture.build("nba")
        self.assertNotIn("moments", original)
        review["evidenceId"] = original["leads"][0]["evidenceId"]
        replay = build_dossier("nba", NAME, "nba:41", root=fixture.root, offline=True,
                               moment_reviews=[review])
        moment, = replay.pop("moments")
        self.assertEqual(moment["opponent"], "Canada")
        self.assertEqual(moment["gameClock"], "00:05")
        self.assertIsNone(moment["recordingOffset"])
        self.assertEqual(replay, original)
