import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts.research.nba import espn, wikidata
from scripts.research.nba.__main__ import collect
from scripts.research.sources import Sources, encode


def log():
    event = dict(id="1", team=dict(id="2", abbreviation="ABC"),
                 opponent=dict(id="1", displayName="Other"), homeTeamId="1", awayTeamId="2",
                 homeTeamScore="98", awayTeamScore="104", gameDate="2024-01-02T02:30:00Z")
    group = dict(events=[dict(eventId="1", stats=["4", "26", "8"])])
    return dict(filters=[dict(name="season", value="2024")], events={"1": event},
                seasonTypes=[dict(displayName="2023-24 Regular Season", categories=[group])],
                labels=["AST", "PTS", "REB"])


def season():
    return dict(teams={"abc": dict(id="2", displayName="ABC Team")}, categories=[
        dict(name="averages", displayName="Regular Season Averages", labels=["REB", "AST", "PTS", "FG%", "GP"],
             statistics=[dict(season=dict(year=y, displayName=str(y)), teamSlug="abc", teamId="2",
                              stats=["8", "4", "26", "49.1", "1"]) for y in (2024, 2025)])])


class NbaCollectionTests(unittest.TestCase):
    def test_named_columns_cutoff_eastern_date_and_away_score(self):
        rows = espn.seasons(season(), 2024)
        self.assertEqual(len(rows), 1)
        games = espn.games(log(), 2024)
        self.assertEqual(games[0]["dateET"], "2024-01-01")
        self.assertEqual(games[0]["teamScore"], 104)
        self.assertEqual(games[0]["stats"]["PTS"], 26)
        self.assertFalse(espn.reconcile(rows, games, 2024))
        games[0]["stats"]["PTS"] = 25
        self.assertEqual(len(espn.reconcile(rows, games, 2024)), 1)

    def test_exhibition_and_cup_final_do_not_inflate_season(self):
        for note, expected in [("NBA All-Star Game", "all_star"),
                               ("NBA In-Season Tournament Championship", "cup_final"),
                               ("NBA Cup - Semifinals", "regular")]:
            data = log()
            data["events"]["1"]["eventNote"] = note
            self.assertEqual(espn.games(data, 2024)[0]["phase"], expected)
        self.assertEqual(espn.phase("Play In Regular Season", ""), "play_in")

    def test_malformed_or_wrong_season_never_becomes_zero(self):
        with self.assertRaises(ValueError):
            espn.games(log(), 2023)
        data = log()
        stats = data["seasonTypes"][0]["categories"][0]["events"][0]["stats"]
        stats.pop()
        with self.assertRaises(ValueError):
            espn.games(data, 2024)
        stats.append("--")
        with self.assertRaises(ValueError):
            espn.games(data, 2024)

    def test_preserve_return_spells_and_ignore_zero_appearances(self):
        rows = [dict(endYear=y, games=n, team=t) for y, n, t in
                [(2001, 80, "A"), (2002, 1, "A"), (2003, 0, "B"), (2004, 20, "A")]]
        self.assertEqual([t["lastEndYear"] for t in espn.timeline(rows)], [2002, 2004])

    def test_ambiguous_or_wrong_identity_is_rejected(self):
        with self.assertRaises(ValueError):
            espn.identity(dict(athlete=dict(id="1", displayName="A")), "2", "A")
        with self.assertRaises(ValueError):
            espn.identity(dict(athlete=dict(id="1", displayName="A")), "1", "B")
        source = unittest.mock.Mock()
        source.get.return_value = dict(results=dict(bindings=[{}, {}]))
        with self.assertRaises(ValueError):
            wikidata.collect(source, "1", 2024)

    def test_wikidata_qualifier_dates_and_future_numbers(self):
        def snak(v):
            return dict(snaktype="value", datavalue=dict(value=v))
        def claim(v, **qualifiers):
            return dict(id="statement", mainsnak=snak(v), qualifiers={k: [snak(q)] for k, q in qualifiers.items()})
        future = dict(time="+2025-00-00T00:00:00Z", precision=9)
        claims = dict(P3685=[claim("1")], P54=[claim(dict(id="Q2"), P1618="0"),
                                              claim(dict(id="Q3"), P580=future)],
                      P1618=[claim("23", P54=dict(id="Q3"))],
                      P166=[claim(dict(id="Q4"), P585=future), claim(dict(id="Q5"))])
        source = unittest.mock.Mock()
        source.get.side_effect = [dict(results=dict(bindings=[dict(player=dict(value="entity/Q1"))])),
                                  dict(entities=dict(Q1=dict(claims=claims))), dict(entities={})]
        data = wikidata.collect(source, "1", 2024)
        self.assertEqual(data["memberships"][0]["numbers"], ["0"])
        self.assertEqual(data["jerseyStatements"], [])
        self.assertEqual([a["id"] for a in data["awards"]], ["Q5"])
        self.assertEqual(data["awards"][0]["years"], [])

    def test_offline_replay_missing_source_and_cache_integrity(self):
        with tempfile.TemporaryDirectory() as directory, patch("scripts.research.sources.urlopen") as fetch, \
                patch("scripts.research.sources.time.sleep"):
            path = Path(directory)
            payloads = [dict(athlete=dict(id="1", displayName="Example")), season(), log(),
                        dict(results=dict(bindings=[]))]
            fetch.side_effect = [io.BytesIO(json.dumps(d).encode()) for d in payloads]
            first = collect(Sources(path), "1", "Example", 2024)
            replay = collect(Sources(path, offline=True), "1", "Example", 2024)
            self.assertEqual(encode(first), encode(replay))
            self.assertIn("wikidata", first["issues"][0])
            self.assertEqual(first["regularSeasonCheck"], "matched")
            self.assertEqual(fetch.call_count, 4)
            with self.assertRaises(FileNotFoundError):
                Sources(path, offline=True).get("unknown", "https://example.org/")
            (path / first["sources"]["profile"]["sha256"]).write_bytes(b"{}")
            with self.assertRaisesRegex(ValueError, "integrity"):
                collect(Sources(path, offline=True), "1", "Example", 2024)
