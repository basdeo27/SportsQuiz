import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from scripts.research.dossier import build_dossier
from scripts.research.identity import IdentityGap
from scripts.tests.test_discovery import fixture
from scripts.tests.test_snapshots import BIO, PROFILE, response


NAME = "Jordan Smith"
FACT = "Jordan Smith won the championship in 2019."


@patch("scripts.research.sources.time.sleep")
class DossierTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.calls = []
        self.fail = False

    def fetch(self, request, timeout):
        url = request.full_url
        if url.endswith("/robots.txt"):
            return response()
        self.calls.append(url)
        if url == PROFILE and self.fail:
            return response(status=503)
        if url in (BIO, PROFILE):
            return response(f"<p>{FACT}</p>".encode())
        if "query.wikidata.org" in url:
            self.assertIn(self.prop, url)
            data = dict(results=dict(bindings=[dict(player=dict(value="http://www.wikidata.org/entity/Q41"))]))
        elif url.endswith("/Q41.json"):
            data = dict(entities=dict(Q41=fixture(self.prop, self.pid, biography=BIO)))
        elif url.endswith("/landing"):
            data = dict(playerId=self.pid, firstName=dict(default="Jordan"), lastName=dict(default="Smith"))
        else:
            data = dict(athlete=dict(id=self.pid, displayName=NAME))
        return response(json.dumps(data).encode())

    def build(self, league, **options):
        self.prop, self.pid = ("P3685", "41") if league == "nba" else ("P739", "1234567")
        return build_dossier(league, NAME, league + ":" + self.pid, root=self.root,
                             transport=options.pop("transport", self.fetch), **options)

    def test_both_leagues_replay_and_reuse(self, sleep):
        for league in ("nba", "nhl"):
            with self.subTest(league=league):
                result = self.build(league)
                path = self.root / "dossiers" / (result["stableId"] + ".json")
                stored = json.loads(path.read_text())
                self.assertEqual(stored, result)
                self.assertEqual(stored["schemaVersion"], 1)
                fact, = stored["rankedFacts"]
                self.assertEqual(fact["text"], FACT)
                self.assertIn(fact["sourceId"], {s["sourceId"] for s in stored["sources"]})
                self.assertIn("entity", stored["provenance"])
                blocked = Mock(side_effect=AssertionError("Unexpected fetch"))
                self.assertEqual(self.build(league, offline=True, transport=blocked), result)
                self.assertEqual(self.build(league, transport=blocked), result)

    def test_resume_then_selective_refresh(self, sleep):
        self.fail = True
        partial = self.build("nhl")
        self.assertEqual(partial["stages"]["collection"], "partial")
        self.assertEqual(partial["failures"][0]["url"], PROFILE)
        self.assertTrue(partial["rankedFacts"])
        self.calls.clear()
        self.fail = False
        resumed = self.build("nhl")
        self.assertEqual(self.calls, [PROFILE])
        self.assertEqual(resumed["stages"]["collection"], "complete")
        self.assertFalse(resumed["failures"])
        self.calls.clear()
        self.build("nhl", refresh=[BIO])
        self.assertEqual(self.calls, [BIO])

    def test_wrong_name_cannot_reuse_identity(self, sleep):
        self.build("nba")
        with self.assertRaises(IdentityGap):
            build_dossier("nba", "Someone Else", "nba:41", root=self.root, offline=True)
