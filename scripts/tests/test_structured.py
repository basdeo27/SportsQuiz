import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from scripts.research.drafts import export
from scripts.research.identity import PlayerIdentity
from scripts.research.structured import select_structured


class Fixtures:
    def __init__(self):
        self.records = {"seasons": dict(url="https://example.org/profile")}
        self.responses = {}

    def get(self, key, url):
        response = self.responses[url.split("/")[-2] if key == "box" else key]
        self.records[key] = dict(url=url)
        return response


class SelectionTests(unittest.TestCase):
    def test_traded_player_and_private_export(self):
        player = PlayerIdentity("nba", "nba:99999999", "Riley North", (), {"espn": "99999999"})
        def season(year, team, points, aggregate=False):
            return dict(endYear=year, team=team, games=42, perGame=dict(PTS=points, REB=4, AST=3),
                        source="seasons", aggregate=aggregate)

        def game(event, phase, points, day):
            return dict(eventId=event, dateET=day, phase=phase, stats=dict(PTS=points, REB=3, AST=5),
                        team="BLU", opponent="Reds", teamScore=98, opponentScore=92, source="games")

        data = dict(player=dict(name=player.canonical_name, espnId="99999999"),
                    sources={k: dict(url="https://example.org/Riley") for k in ("seasons", "games", "entity", "awards")},
                    seasons=[season(2022, "Reds", 10), season(2022, "Blues", 20),
                             season(2022, "Totals", 30, True), season(2023, "Reds", 40)],
                    games=[game("1", "regular", 12, "2022-03-04"), game("2", "play_in", 30, "2022-04-14"),
                           game("3", "playoffs", 24, "2022-04-23"), game("4", "regular", 60, "2022-11-02"), {}],
                    honours=dict(cutoff=2022, results={"regular-season MVP": [2022, 2023]}, referenceId="private"),
                    wikidata=dict(labels={"Q1": dict(name="Blues")},
                                  memberships=[dict(id="Q1", numbers=["00"], statement="Riley North")]))
        candidates, gaps = select_structured(player, data, 2022)
        self.assertEqual(gaps, {})
        self.assertEqual([c["dailyHint"]["type"] for c in candidates],
                         ["STAT_LINE", "STAT_LINE", "TEXT", "ACCOMPLISHMENTS", "TEXT"])
        season_card, game_card, jersey, honours, route = candidates
        self.assertIn("Blues", season_card["dailyHint"]["statLine"]["label"])
        self.assertIn("Per game", season_card["dailyHint"]["statLine"]["label"])
        self.assertIn("play-in", game_card["dailyHint"]["statLine"]["label"])
        self.assertIn("Incomplete", game_card["note"])
        self.assertEqual(jersey["evidence"]["statements"], ["Riley North"])
        self.assertIn("#00", jersey["dailyHint"]["value"])
        self.assertEqual(honours["dailyHint"]["accomplishments"]["entries"][0]["detail"], "2022")
        self.assertEqual([s["team"] for s in route["evidence"]["spans"]], ["Reds", "Blues"])
        jersey["note"] = "Riley North"
        with TemporaryDirectory() as directory:
            export(dict(subjects=[dict(id=player.stable_id)], candidates=candidates), Path(directory))
            public = (Path(directory) / "daily-hints.json").read_text()
            self.assertEqual(json.loads(public)[player.stable_id], [c["dailyHint"] for c in candidates])
            self.assertNotRegex(public, "Riley|https|private|note|2023")

    def test_goalie_and_missing_box(self):
        player = PlayerIdentity("nhl", "nhl:9999999", "Casey West", (), {"nhl": "9999999"})
        row = dict(season=20212022, sequence=1, leagueAbbrev="NHL", gameTypeId=2, gamesPlayed=50,
                   teamName=dict(default="Greens"), wins=30, shutouts=4, goalsAgainstAvg=2.456, savePctg=.921)
        profile = dict(playerId=9999999, position="G", seasonTotals=[row, dict(row, season=20222023, gamesPlayed=60)],
                       awards=[dict(trophy=dict(default="Best Goalie"), seasons=[dict(seasonId=20212022),
                                                                                dict(seasonId=20222023)])])
        sources = Fixtures()
        for stage in (2, 3):
            game = dict(gameDate="2022-05-02", gameId=stage, homeRoadFlag="H", teamAbbrev="GRN",
                        opponentAbbrev="RED", shotsAgainst=stage*12, goalsAgainst=1)
            sources.responses[f"games-20212022-{stage}"] = dict(seasonId=20212022, gameTypeId=stage, gameLog=[game])
            goalie = dict(playerId=9999999, position="G", sweaterNumber=31, shotsAgainst=stage*12,
                          goalsAgainst=1, saves=stage*12-1)
            sources.responses[str(stage)] = dict(id=stage, gameDate=game["gameDate"], gameType=stage, season=20212022,
                homeTeam=dict(abbrev="GRN", score=3), awayTeam=dict(abbrev="RED", score=1),
                playerByGameStats=dict(homeTeam=dict(goalies=[goalie])))
        candidates, gaps = select_structured(player, profile, 2022, sources=sources)
        self.assertFalse(gaps)
        season, game, jersey, board, route = [c["dailyHint"] for c in candidates]
        self.assertEqual([s["value"] for s in season["statLine"]["stats"]], ["50", "30", "2.46", ".921", "4"])
        self.assertIn("playoffs", game["statLine"]["label"])
        self.assertEqual([s["name"] for s in game["statLine"]["stats"]], ["SA", "SV", "GA"])
        self.assertEqual(jersey["value"], "NHL · GRN · #31")
        self.assertEqual(board["accomplishments"]["entries"][0]["count"], 1)
        self.assertIn("June 2022", route["value"])
        del sources.responses["3"]
        fallback, _ = select_structured(player, profile, 2022, sources=sources)
        self.assertIn("regular season", fallback[1]["dailyHint"]["statLine"]["label"])
        del sources.responses["2"]
        _, gaps = select_structured(player, profile, 2022, sources=sources)
        self.assertEqual(set(gaps), {"game_stats", "jersey"})

    def test_skater_trade_missing_totals_and_spoiler(self):
        player = PlayerIdentity("nhl", "nhl:9999999", "Casey West", (), {"nhl": "9999999"})
        first = dict(season=20212022, sequence=1, leagueAbbrev="NHL", gameTypeId=2, gamesPlayed=30,
                     teamName=dict(default="Greens"), goals=10, assists=18, points=28)
        second = dict(first, sequence=2, gamesPlayed=40, teamName=dict(default="Reds"))
        del second["points"]
        profile = dict(playerId=9999999, position="D", seasonTotals=[second, first, dict(first, gameTypeId=3)],
                       awards=[dict(trophy=dict(default="Casey West Trophy"), seasons=[dict(seasonId=20212022)])])
        candidates, gaps = select_structured(player, profile, 2022, sources=Fixtures())
        self.assertEqual(set(gaps), {"game_stats", "jersey", "trophies"})
        season, route = [c["dailyHint"] for c in candidates]
        self.assertEqual([s["name"] for s in season["statLine"]["stats"]], ["GP", "G", "A", "P"])
        self.assertIn("Greens (2021–22) → Reds (2021–22)", route["value"])
