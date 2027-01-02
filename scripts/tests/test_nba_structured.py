import unittest

from scripts.research.nba.structured import cabinet, history, present, stat_line


class StructuredTests(unittest.TestCase):
    def setUp(self):
        self.data = dict(player=dict(espnId="1966"), seasonEndYear=2024, seasons=[
            dict(endYear=y, games=60, team=team) for y, team in [
                (2012, "Miami Heat"), (2013, "Miami Heat"),
                (2016, "Cleveland Cavaliers"), (2020, "Los Angeles Lakers")]])
        self.evidence = dict(seasons={"regular-season MVP": [2009, 2010, 2012, 2013],
                                      "All-Star selection": [2005, 2005, 2025]})

    def test_honours_are_distinct_and_medals_balance(self):
        card, refs = cabinet(self.data, self.evidence, history())
        entries = {e["name"]: e for e in card["accomplishments"]["entries"]}
        for label in ("NBA championships", "NBA regular-season MVP", "NBA Finals MVP"):
            self.assertEqual(entries[label]["count"], 4)
        self.assertEqual(entries["NBA All-Star selections"]["count"], 1)
        medals = entries["Olympic basketball medals"]
        self.assertEqual(medals["count"], 4)
        self.assertEqual(medals["medals"], [dict(medal="GOLD", count=3), dict(medal="BRONZE", count=1)])
        self.assertIn("finalsMvp", refs)
        self.assertIn("olympics", refs)

    def test_cutoff_and_missing_titles(self):
        self.data["seasonEndYear"] = 2010
        card, refs = cabinet(self.data, self.evidence, history())
        self.assertEqual(refs, ["olympics"])
        self.assertEqual([e["count"] for e in card["accomplishments"]["entries"]], [2, 1, 2])

    def test_wrong_team_blocks_championship(self):
        self.data["seasons"][0]["team"] = "Other"
        with self.assertRaises(ValueError):
            cabinet(self.data, self.evidence, history())

    def test_season_percentages_and_averages(self):
        self.data["seasons"][0].update(perGame=dict(PTS=20, REB=6.3, AST=7), fieldGoalPct=51.2)
        card = stat_line(self.data, dict(team="Miami Heat", seasonEnd=2012), True)
        self.assertIn("Per game", card["statLine"]["label"])
        self.assertEqual(card["statLine"]["stats"], [
            dict(name="PTS", value="20.0"), dict(name="REB", value="6.3"),
            dict(name="AST", value="7.0"), dict(name="FG%", value="51.2")])

    def test_historical_game_omits_unverified_score(self):
        self.data["historicalGame"] = dict(dateET="1990-03-28", team="CHI", opponent="Cleveland",
                                           phase="regular", stats=dict(PTS=69, REB=18, AST=6, STL=4))
        line = stat_line(self.data, dict(manual=True), False)["statLine"]
        self.assertTrue(line["label"].endswith("CHI vs Cleveland"))
        self.assertEqual(line["stats"][-1], dict(name="STL", value="4"))

    def test_private_metadata_stays_out_of_text_cards(self):
        for kind in ["timeline", "jersey"]:
            hint = dict(category=kind, evidence=dict(private="hidden"), text="NBA · #0")
            self.assertEqual(present(hint, {}, None), dict(type="TEXT", value=hint["text"]))
