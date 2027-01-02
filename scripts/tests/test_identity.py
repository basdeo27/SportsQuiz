import unittest
from unittest.mock import Mock

from scripts.research.identity import IdentityGap, resolve_player
from scripts.research.nba import espn
from scripts.research.nhl import collector


class IdentityTests(unittest.TestCase):
    """Provider responses use synthetic IDs except for the ID-specific Ovechkin alias."""

    def test_nba_active_and_retired(self):
        for pid, name, canonical, alias in [
            ("10001", "Alperen Sengun", "Alperen Şengün", "A. Şengün"),
            ("10002", "M. Jordan", "Michael Jordan", "M. Jordan"),
        ]:
            with self.subTest(name=name):
                sources = Mock()
                sources.get.return_value = {"athlete": dict(id=int(pid), displayName=canonical,
                                                            shortName=alias)}
                player = resolve_player(sources, "NBA", name, "nba:" + pid)
                self.assertEqual(player.canonical_name, canonical)
                self.assertEqual(player.aliases, (alias,))
                self.assertEqual(player.source_ids, {"espn": pid})
                sources.get.assert_called_once_with("profile", espn.BASE + pid)

    def test_nhl_active_and_retired(self):
        for pid, name, first, last, alias in [
            ("8471214", "Alexander Ovechkin", "Alex", "Ovechkin", "Alexander Ovechkin"),
            ("1000002", "Teemu Selanne", "Teemu", "Selänne", "Teemu Selanne"),
        ]:
            with self.subTest(name=name):
                sources = Mock()
                sources.get.return_value = dict(playerId=int(pid), firstName=dict(default=first),
                                                lastName=dict(default=last))
                if first == "Teemu":
                    sources.get.return_value.update(firstName=dict(default=first, en=first),
                                                    lastName=dict(default=last, en="Selanne"))
                player = resolve_player(sources, "nhl", name, "nhl:" + pid)
                self.assertEqual(player.canonical_name, first + " " + last)
                self.assertIn(alias, player.aliases)
                self.assertEqual(player.source_ids, {"nhl": pid})
                sources.get.assert_called_once_with("seasons", collector.API + pid + "/landing")

    def test_namesakes_require_explicit_id(self):
        sources = Mock()
        with self.assertRaisesRegex(IdentityGap, "distinguish"):
            resolve_player(sources, "nba", "John Smith", None)
        sources.get.assert_not_called()
        profiles = {espn.BASE + pid: {"athlete": dict(id=pid, displayName="John Smith")}
                    for pid in ("41", "42")}
        sources.get.side_effect = lambda key, url: profiles[url]
        self.assertEqual(resolve_player(sources, "nba", "John Smith", "nba:42").stable_id, "nba:42")
        sources.get.return_value = profiles[espn.BASE + "41"]
        sources.get.side_effect = None
        with self.assertRaisesRegex(IdentityGap, "ID conflicts"):
            resolve_player(sources, "nba", "John Smith", "nba:42")

    def test_invalid_inputs_never_fetch(self):
        sources = Mock()
        for league, key, gap in [("mlb", "mlb:1", "Unsupported"), ("nhl", "nba:1234567", "NHL ID"),
                                 ("nba", "nba:1/2", "ESPN ID"), ("nhl", "nhl:1", "NHL ID")]:
            with self.assertRaisesRegex(IdentityGap, gap):
                resolve_player(sources, league, "John Smith", key)
        sources.get.assert_not_called()

    def test_nhl_conflicts(self):
        sources = Mock()
        sources.get.return_value = dict(playerId=1234567, firstName={"default": "Alex"},
                                        lastName={"default": "Smith"})
        with self.assertRaisesRegex(IdentityGap, "ID conflicts"):
            resolve_player(sources, "nhl", "Alex Smith", "nhl:1234568")
        with self.assertRaisesRegex(IdentityGap, "Name mismatch"):
            resolve_player(sources, "nhl", "Alex Jones", "nhl:1234567")
