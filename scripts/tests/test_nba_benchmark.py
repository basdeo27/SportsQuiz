import unittest
from datetime import date
from unittest.mock import Mock

from scripts.research.nba import benchmark, espn


class BenchmarkTest(unittest.TestCase):
    def test_all_reference_sections_have_unique_ids_and_parseable_dates(self):
        entries = benchmark.targets(benchmark.REFERENCE.read_text(encoding="utf-8"))
        self.assertEqual(len(entries), 20)
        self.assertEqual(len(set(benchmark.IDS.values())), 20)
        name, season, game, _ = entries["nba_012"]
        self.assertEqual((name, season, game), ("Luka Dončić", 2024, date(2022, 12, 27)))

    def test_missing_extras_cannot_match(self):
        row = dict(stats={"PTS": 60, "REB": 10, "AST": 11})
        check = benchmark.compare("60 PTS · 10 REB · 11 AST · 4 STL", row)
        self.assertEqual(check["status"], "different")
        self.assertEqual(check["differences"], {"STL": {"reference": "4", "collected": None}})
        self.assertEqual(benchmark.compare("60 PTS · 10 REB", None)["status"], "missing")

    def test_aggregate_is_used_for_checks_but_never_becomes_a_team(self):
        data = dict(teams={}, categories=[dict(name="averages", displayName="Regular Season Averages",
                    labels=["PTS", "AST", "GP", "REB", "FG%"], statistics=[
                        dict(teamSlug="2023-24 Totals", season=dict(year=2024, displayName="2023-24"),
                             stats=["20", "5", "1", "2", "50"])])])
        rows = espn.seasons(data, 2024)
        self.assertTrue(rows[0]["aggregate"])
        self.assertEqual(espn.timeline(rows), [])
        self.assertEqual(espn.reconcile(rows + [dict(rows[0], aggregate=False, games=5)],
                                        [dict(phase="regular", stats={"PTS": 20, "AST": 5, "REB": 2})], 2024), [])

    def test_manual_source_is_keyed_by_both_player_and_date(self):
        day = date(1980, 5, 16)
        game, source = benchmark.historical_game("2334", day)
        self.assertEqual(source["method"], "manual")
        self.assertEqual(game["stats"]["PTS"], 42)
        self.assertEqual(benchmark.historical_game("2335", day), (None, None))
        self.assertEqual(benchmark.historical_game("2334", date(1980, 5, 15)), (None, None))

    def test_archival_csv_rejects_identity_conflict(self):
        sources = Mock()
        sources.get.return_value = "season,player_id,player,lg,team\n1986,birdla01,Wrong,NBA,BOS\n"
        with self.assertRaisesRegex(ValueError, "identity"):
            benchmark.bird_seasons(sources, 2024)

    def test_no_game_log_is_reported_explicitly(self):
        with self.assertRaisesRegex(ValueError, "No ESPN"):
            espn.games({"filters": []}, 1990)
