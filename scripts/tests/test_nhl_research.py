import unittest
from datetime import date
from unittest.mock import Mock

from scripts.research.nhl import collector, hints, medals


class NhlTests(unittest.TestCase):
    def test_roles_and_reference_dates(self):
        rows = list(collector.players())
        self.assertEqual(len(rows), 20)
        lines = [collector.reference(section) for _, _, section in rows]
        self.assertEqual(sum("Olympic" in game for _, _, _, game in lines), 2)
        self.assertEqual(sum("SV%" in line for _, line, _, _ in lines), 3)
        self.assertEqual(lines[0][2], date(1981, 12, 30))

    def test_search_requires_unique_match(self):
        cache = Mock()
        row = dict(name="Jaromir Jagr")
        cache.get.return_value = [row]
        self.assertEqual(collector.search(cache, "Jaromír Jágr"), row)
        cache.get.return_value = [row, row]
        with self.assertRaises(ValueError):
            collector.search(cache, "Jaromír Jágr")

    def test_goalie_precision(self):
        row = dict(gamesPlayed=62, wins=40, goalsAgainstAvg=2.209511, savePctg=.912756, shutouts=4)
        line = hints.stats(row, True, True)
        self.assertEqual(line, {"GP": "62", "W": "40", "GAA": "2.21", "SV%": ".913", "SO": "4"})
        self.assertTrue(hints.matches("62 GP · 40 W · 2.21 GAA · .913 SV% · 4 SO", line))
        self.assertFalse(hints.matches(".914 SV%", line))

    def test_conflicting_totals(self):
        with self.assertRaises(ValueError):
            hints.stats(dict(shotsAgainst=63, saves=63, goalsAgainst=1), True, False)
        with self.assertRaises(ValueError):
            hints.stats(dict(goals=1, assists=2, points=1), False, False)
        self.assertFalse(hints.matches("1 penalty-shot G", {"G": "0"}))

    def test_only_played_nhl_regular_seasons(self):
        row = dict(leagueAbbrev="NHL", gameTypeId=2, season=20232024, gamesPlayed=45,
                   teamName=dict(default="Team"), sequence=1, goals=2, assists=5, points=7)
        data = dict(position="D", seasonTotals=[row, dict(row, gameTypeId=3), dict(row, leagueAbbrev="AHL"),
                                               dict(row, season=20242025), dict(row, gamesPlayed=0)])
        self.assertEqual([s["endYear"] for s in hints.seasons(data)], [2024])

    def test_award_years_and_olympic_breakdown(self):
        data = dict(awards=[dict(trophy=dict(default="Stanley Cup"),
                                 seasons=[dict(seasonId=y) for y in [20232024, 20232024, 20242025]])])
        html = "<table><tr><th>Games</th><th>Gold</th><th>Silver</th><th>Bronze</th></tr>"
        for year in [1998, 2002, 2026]:
            html += f"<tr><td>{year}</td><td><a>Test Player</a></td><td></td><td></td></tr>"
        board, awards, years = hints.honours(data, "Test Player", medals.podiums(html + "</table>", 2024))
        self.assertEqual(years["GOLD"], [1998, 2002])
        self.assertEqual(awards["Stanley Cup"], [2024])
        self.assertEqual(board["entries"][-1]["count"], 2)
