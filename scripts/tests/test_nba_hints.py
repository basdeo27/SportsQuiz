import unittest

from scripts.research.nba import hints, honours


class HintTests(unittest.TestCase):
    def setUp(self):
        self.stats = dict(PTS=21, REB=10, AST=8)
        self.season = dict(endYear=2024, team="Boston Celtics", games=60,
                           perGame=self.stats, source="seasons")
        self.data = dict(player=dict(name="Example Player"), seasons=[self.season],
                         seasonEndYear=2024, gameLogEndYear=2024,
                         sources={"seasons": dict(url="https://example.org/seasons")})

    def test_season_eligibility(self):
        for change in [dict(games=39), dict(aggregate=True), dict(endYear=2025)]:
            self.data["seasons"].append(dict(self.season, perGame=dict(self.stats, PTS=40), **change))
        self.data["seasons"].append(dict(self.season, endYear=2022))
        drafts = list(hints.seasons(self.data))
        self.assertEqual([h["evidence"]["seasonEnd"] for h in drafts], [2022, 2024])
        self.data["seasons"] = [self.season, dict(self.season, endYear=2022)]
        self.assertEqual(len(hints.spells(self.data)), 2)

    def test_games(self):
        game = dict(stats=self.stats, team="BOS", opponent="Miami Heat", phase="playoffs",
                    teamScore=100, opponentScore=90, dateET="2024-05-01", eventId="1", source="games")
        self.data["games"] = [dict(game, phase="cup_final"), dict(game, teamScore=90)]
        self.data["historicalGame"] = dict(game, source="historicalGame")
        self.assertTrue(next(hints.games(self.data))["evidence"]["manual"])
        self.data["games"].append(game)
        self.assertIn("100–90", next(hints.games(self.data))["text"])

    def test_jersey_needs_team(self):
        claim = dict(teamIds=[], number="0", statement="abc")
        self.data["wikidata"] = dict(labels={"Q1": dict(name="Boston Celtics")}, jerseyStatements=[claim])
        self.assertFalse(list(hints.jerseys(self.data)))
        claim["teamIds"].append("Q1")
        self.assertIn("#0", next(hints.jerseys(self.data))["text"])

    def test_awards(self):
        row = dict(player_id="a", season="2023", winner="TRUE", award="nba mvp")
        tables = dict(awards=[row, row, dict(row, season="2024", winner="FALSE"),
                              dict(row, season="2025"), dict(row, season="2022", player_id="b")])
        self.assertEqual(honours.extract(tables, "a", 2024), {"regular-season MVP": [2023]})

    def test_spoilers(self):
        for text in ["Doncic", "LD", "Wonder Boy", "@handle"]:
            self.assertTrue(hints.spoiler(text, "Luka Dončić", ["Wonder Boy"]))

    def test_gaps(self):
        drafts, gaps = hints.generate(self.data)
        self.assertEqual(len(drafts), 2)
        self.assertEqual(set(gaps), {"game_stats", "jersey", "trophies"})
        self.data["sources"].clear()
        drafts, gaps = hints.generate(self.data)
        self.assertFalse(drafts)
        self.assertEqual(gaps["season_stats"], "Missing HTTPS source")
