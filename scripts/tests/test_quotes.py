import unittest

from scripts.research.quotes import extract_quotes, player_quotes
from scripts.tests.test_snapshots import PLAYER, PROFILE


RECORD = dict(sourceId="profile", sha256="digest", url=PROFILE, speakers=["Alex West"],
              occasion="Postgame interview", spokenAt="2025-03-01",
              publishedAt="2025-03-02", retrievedAt="2025-03-03")


def extract(page, **fields):
    return extract_quotes(PLAYER, [(page, dict(RECORD, **fields))])


class QuoteTests(unittest.TestCase):
    def test_private_provenance_and_public_projection(self):
        page = ('é\r\n<p>Jordan Smith said, “I stayed late.”</p>'
                '<blockquote>Alex West said about Jordan Smith: "Always first in."</blockquote>')
        groups = extract(page)
        for group, speaker in (("by", "Jordan Smith"), ("about", "Alex West")):
            row, = groups[group]
            self.assertEqual(row["speaker"], speaker)
            self.assertEqual(page[row["start"]:row["end"]], row["text"])
            for key in RECORD.keys() - {"speakers"}:
                self.assertEqual(row[key], RECORD[key])
        self.assertEqual(player_quotes(PLAYER, groups),
                         {"by": ["I stayed late."], "about": ["Always first in."]})

    def test_no_inference_from_headlines_nested_or_ambiguous_speech(self):
        page = """
        <h1>Jordan Smith said, "We won."</h1>
        <p>Jordan Smith: Another great season</p>
        <p>Jordan Smith said, “Alex yelled ‘Run!’ twice.”</p>
        <p>Alex West said, “Jordan Smith said, "Ready."”</p>
        <p>Jordan Smith and Alex West said, "We agree."</p>
        <p>Alex West said about him, "So fast."</p>
        <p>Unknown Person said about Jordan Smith, "So fast."</p>
        <p>Jordan Smith might have said, "Made up."</p>
        <p>Jordan Smith said, "One." "Two."</p>
        """
        self.assertEqual(extract(page), {"by": [], "about": []})
        invented = '<p>An invented exchange follows.</p><p>Jordan Smith: "Hello."</p>'
        self.assertFalse(extract(invented)["by"])
        for occasion in ("", "Fictional interview"):
            self.assertFalse(extract('<p>Jordan Smith: "Hello."</p>', occasion=occasion)["by"])

    def test_flags_and_spoilers(self):
        groups = extract('<p>Jordan Smith recalled, "I … kept going."</p>',
                         occasion="Translated video interview")
        self.assertEqual(groups["by"][0]["flags"],
                         ["translation", "recollection", "omission", "transcriptionLead"])
        self.assertFalse(player_quotes(PLAYER, groups)["by"])
        groups = extract('<p>Jordan Smith: "Smith—here."</p>'
                         '<p>Alex West said about Jordan Smith, "I am Alex West."</p>')
        self.assertEqual(player_quotes(PLAYER, groups), {"by": [], "about": []})

    def test_repeat_and_limits_across_sources(self):
        page = "".join(f'<p>Jordan Smith said, "Game {i}."</p>'
                       f'<p>Alex West said about Jordan Smith, "Goal {i}."</p>'
                       for i in range(7))
        groups = extract_quotes(PLAYER, [('<p>Jordan Smith: “Game 0!”</p>', RECORD),
                                         (page, dict(RECORD, sourceId="second"))])
        self.assertEqual([row["text"] for row in groups["by"]],
                         ["Game 0!", "Game 1.", "Game 2.", "Game 3.", "Game 4."])
        self.assertEqual(len(groups["about"]), 5)
