import unittest
from unittest.mock import Mock

from scripts.research.discovery import discover_sources
from scripts.research.identity import resolve_player


def snak(value):
    return dict(snaktype="value", datavalue=dict(value=value))


def fixture(prop, pid, references=(), biography=None):
    refs = [dict(snaks={"P854": [snak(url)], "P1476": [snak(dict(text=title))]})
            for url, title in references]
    return dict(claims={prop: [dict(mainsnak=snak(pid), references=refs)]},
                sitelinks=dict(enwiki=dict(url=biography)))


class DiscoveryTests(unittest.TestCase):
    def setUp(self):
        sources = Mock()
        sources.get.return_value = dict(athlete=dict(id=41, displayName="Jordan Smith"))
        self.player = resolve_player(sources, "nba", "Jordan Smith", "nba:41")

    def test_nba_rank_and_normalize(self):
        bio = "https://en.wikipedia.org/wiki/Jordan_Smith_(basketball)"
        article = "https://www.espn.com/story?a=1&b=2"
        entity = fixture("P3685", "41", [
            ("https://apnews.com/story", "Jordan Smith wins"),
            ("http://WWW.ESPN.COM:80/story/?b=2&utm_source=x&a=1#top", "Jordan Smith interview"),
            (article, "Jordan Smith signs"),
            ("https://www.nba.com/news/other", "Alex Smith interview"),
        ], bio)
        entity["claims"]["P3647"] = [dict(mainsnak=snak("902"))]
        result = discover_sources(self.player, entity)
        self.assertEqual(result.gaps, ())
        self.assertEqual([(c.source_type, c.url) for c in result.candidates], [
            ("profile", "https://www.nba.com/player/902"), ("biography", bio),
            ("interview", article), ("news", "https://apnews.com/story")])
        self.assertTrue(all(c.reason and c.stable_id == "nba:41" for c in result.candidates))

    def test_nhl_missing_biography(self):
        sources = Mock()
        sources.get.return_value = dict(playerId=1234567, firstName=dict(default="Alex"),
                                        lastName=dict(default="Smith"))
        player = resolve_player(sources, "nhl", "Alex Smith", "nhl:1234567")
        result = discover_sources(player, fixture("P739", "1234567", [
            ("https://www.sportsnet.ca/story", "Alex Smith scores"),
            ("https://www.nhl.com/news/other", "Jordan Smith scores")]))
        self.assertEqual(result.gaps, ("biography",))
        self.assertEqual([c.url for c in result.candidates],
                         ["https://www.nhl.com/player/1234567", "https://www.sportsnet.ca/story"])
        self.assertTrue(all(c.stable_id == player.stable_id for c in result.candidates))

    def test_same_name_wrong_id_and_missing_entity(self):
        entity = fixture("P3685", "42", [("https://apnews.com/story", "Jordan Smith")],
                         "https://en.wikipedia.org/wiki/Jordan_Smith")
        for data in (entity, None, {"sitelinks": {}}):
            result = discover_sources(self.player, data)
            self.assertFalse(result.candidates)
            self.assertEqual(result.gaps, ("profile", "biography", "references"))

    def test_unsafe_destinations_and_wrong_biography(self):
        urls = ["http://localhost/x", "https://127.0.0.1/x", "https://[::1]/x",
                "https://10.0.0.2/x", "https://espn.com@internal/x", "file:///tmp/x",
                "ftp://espn.com/x", "https://espn.com.local/x", "https://[bad/x"]
        entity = fixture("P3685", "41", [(url, "Jordan Smith") for url in urls],
                         "https://en.wikipedia.org/wiki/Alex_Smith")
        self.assertFalse(discover_sources(self.player, entity).candidates)
