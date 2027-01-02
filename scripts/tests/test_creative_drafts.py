import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from scripts.research.creative_drafts import generate
from scripts.research.nba import creative as nba
from scripts.research.nhl import creative as nhl
from scripts.research.ranking import rank_passages
from scripts.tests.test_classify import fixture


def dossier(league="nba", count=1):
    snapshot = fixture(*(f"won the championship in {2010+i}." for i in range(count)))
    stable = league + (":41" if league == "nba" else ":1234567")
    snapshot["stableId"] = stable
    for row in snapshot["passages"]:
        row["stableId"] = stable
    player = dict(stable_id=stable, league=league, canonical_name="Jordan Smith", aliases=["Ace"])
    facts = rank_passages(snapshot, limit=count)
    for fact in facts:
        fact["text"] = next(row["text"] for row in snapshot["passages"]
                            if fact["evidenceId"].endswith(f':{row["start"]}:{row["end"]}'))
    return dict(snapshot, schemaVersion=1, identity=player, rankedFacts=facts)


def reply(text, **extra):
    return dict(model="mock", templates=dict(text=text, connection="The crown represents victory.",
                                            difficulty="hard", **extra))


STORY = "The season ended with a championship victory."
IMAGE = "A golden crown rests beside a calendar."


class CreativeDraftTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def test_league_commands_bypass_topics(self):
        for league, module in (("nba", nba), ("nhl", nhl)):
            data = dossier(league)
            path = self.root / f"{league}.json"
            path.write_text(json.dumps(data))
            with (patch.object(module, "OUT", self.root / league),
                  patch.object(module, "TOPICS", self.root / "absent"),
                  patch.object(module, "MODEL", "mock"), patch("builtins.print"),
                  patch("sys.argv", ["creative", "--dossier", str(path), "--ollama"]),
                  patch("scripts.research.nba.refine.local_json", side_effect=[reply(STORY), reply(IMAGE)])):
                module.main()
            review, = (self.root / league).rglob("drafts.json")
            rows = json.loads(review.read_text())["candidates"]
            self.assertEqual([r["category"] for r in rows], ["story", "image"])
            for row in rows:
                self.assertEqual(row["difficulty"], "hard")
                self.assertIn(row["connection"], review.with_name("review.html").read_text())
                self.assertEqual(row["evidenceIds"], data["rankedFacts"][0]["evidenceIds"])
                self.assertEqual(row["evidence"]["source"]["url"], data["sources"][0]["url"])

    def test_partial_replay_and_model_isolation(self):
        data = dossier()
        first = generate(data, self.root, "mock", Mock(side_effect=[reply(STORY), OSError()]))
        self.assertEqual(first["gaps"][0]["reason"], "unavailable")
        for bad in (None, reply(IMAGE, source="fake"), reply(IMAGE, evidenceIds=["fake"]),
                    reply("A portrait of Ace"), reply("See https://fake.example")):
            provider = Mock(return_value=bad)
            batch = generate(data, self.root, "mock", provider)
            provider.assert_called_once()
            self.assertEqual(batch["candidates"], first["candidates"])
            self.assertEqual(batch["gaps"][0]["reason"], "invalid")
        full = generate(data, self.root, "mock", Mock(return_value=reply(IMAGE)))
        self.assertEqual(len(full["candidates"]), 2)
        self.assertEqual(generate(data, self.root, "mock"), full)
        self.assertFalse(generate(data, self.root, "other")["candidates"])
        self.assertEqual(len(list((self.root / "prompts").glob("*.json"))), 2)
        self.assertIn(first, [json.loads(p.read_text()) for p in self.root.rglob("drafts.json")])

    def test_five_distinct_drafts_per_category(self):
        data = dossier(count=6)
        symbols = ["crown", "medal", "trophy", "laurel", "ribbon"]
        stories = [reply(text) for text in (
            "The season ended in a championship victory.",
            "A title win crowned this campaign.",
            "This competitor emerged as champion.",
            "The race for the championship ended in triumph.",
            "Top honours went to this athlete.",
        )]
        images = [reply(f"A {symbol} on velvet.") for symbol in symbols]
        provider = Mock(side_effect=stories + images)
        batch = generate(data, self.root, "mock", provider)
        self.assertEqual([r["category"] for r in batch["candidates"]], ["story"] * 5 + ["image"] * 5)

    def test_limits_duplicates_and_copying(self):
        data = dossier(count=6)
        self.assertEqual(len(data["rankedFacts"]), 6)
        provider = Mock(side_effect=[reply("won the championship in 2010.")] * 5 + [reply(IMAGE)] * 5)
        batch = generate(data, self.root, "mock", provider)
        self.assertEqual(provider.call_count, 10)
        only, = batch["candidates"]
        self.assertEqual(only["text"], IMAGE)
        data["rankedFacts"][0]["text"] = "Invented"
        with self.assertRaises(ValueError):
            generate(data, self.root, "mock")
