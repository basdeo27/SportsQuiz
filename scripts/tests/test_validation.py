import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from scripts.research.assemble import assemble
from scripts.research.drafts import export
from scripts.research.quotes import extract_quotes
from scripts.research.validation import validate
from scripts.tests.test_assemble import fixture
from scripts.tests.test_quotes import PLAYER, RECORD


def story(source, draft, league="nba", connection=None):
    dossier = fixture()["dossier"]
    dossier["stableId"] = dossier["identity"]["stable_id"] = league + ":41"
    dossier.pop("moments")
    citation = dict(sourceId="report", url="https://example.test/news")
    dossier.update(leads=[dict(evidenceId="one")], passages=[dict(citation, text=source)])
    row = dict(category="story", text=draft, connection=connection, evidenceIds=["one"],
               evidence=dict(source=citation, excerpt=source))
    creative = dict(stableId=dossier["stableId"], candidates=[row], gaps=[])
    return validate(assemble(dossier, creative=creative), dossier=dossier)


class ValidationTests(unittest.TestCase):
    def test_supported_and_changed_claims(self):
        for league, original, changed, reason in [
            ("nba", "supported 40 charities", "raised $40", "Charity"),
            ("nba", "won regular-season MVP", "won Finals MVP", "award type"),
            ("nba", "was executive producer", "was host", "role"),
            ("nba", "raised $4 million", "raised €4 million", "currency"),
            ("nhl", "scored on 2024-03-04", "scored on 2024-04-03", "date"),
            ("nhl", "scored over 30 goals", "scored 30 goals", "qualifier"),
            ("nhl", "recorded 31 assists", "recorded 31 goals", "unit"),
            ("nhl", "had 3 goals and 4 assists", "had 4 goals and 3 assists", "total"),
        ]:
            with self.subTest(original=original):
                source = "Jordan Smith " + original + "."
                good = story(source, "This player " + original, league)
                self.assertEqual("verified", good["candidates"][0]["validation"]["status"])
                bad = story(source, "He " + changed, league)
                self.assertFalse(bad["candidates"])
                row, = bad["audit"]
                self.assertEqual("He " + changed, row["content"])
                self.assertEqual("rejected", row["validation"]["status"])
                self.assertIn(reason, row["validation"]["reasons"][0])
                self.assertEqual(5, next(g["missing"] for g in bad["gaps"] if g["category"] == "story"))

    def test_unresolved_paraphrase_and_private_role(self):
        source = "He was a producer."
        result = story(source, "He worked in television.")
        self.assertEqual("unresolved", result["audit"][0]["validation"]["status"])
        bad = story(source, source, connection="He was a host.")
        self.assertEqual("rejected", bad["audit"][0]["validation"]["status"])

    def test_exact_quote_and_attribution(self):
        page = '<p>Alex West said about Jordan Smith: "Always first in."</p>'
        quotes = extract_quotes(PLAYER, [(page, RECORD)])
        dossier = dict(stableId=PLAYER.stable_id, identity=vars(PLAYER))
        batch = assemble(dossier, quotes=quotes)
        self.assertEqual(1, len(validate(batch, quotes=quotes)["candidates"]))
        self.assertEqual("unresolved", validate(batch)["audit"][0]["validation"]["status"])
        row, = batch["candidates"]
        row["evidence"]["speaker"] = "Someone Else"
        self.assertIn("attribution", validate(batch, quotes=quotes)["audit"][0]["validation"]["reasons"][0])
        row["content"] = "Always first in!"
        self.assertIn("text", validate(batch, quotes=quotes)["audit"][0]["validation"]["reasons"][0])
        self.assertNotIn("validation", row)

    def test_private_audit_survives_export(self):
        inputs = fixture()
        dossier = inputs["dossier"]
        dossier.update(leads=[dict(evidenceId="0")],
                       passages=[dict(text="original", sourceId="news", url="https://example.test/report")])
        batch = assemble(dossier, creative=inputs["creative"])
        for row in batch["candidates"]:
            if row["category"] in ("story", "image"):
                row["evidence"]["source"]["sourceId"] = "news"
        result = validate(batch, dossier=dossier)
        with TemporaryDirectory() as directory:
            root = Path(directory)
            export(result, root)
            audit = json.loads((root / "drafts.json").read_text())["audit"]
            self.assertEqual(10, len(audit))
            self.assertEqual({"rejected", "unresolved"}, {r["validation"]["status"] for r in audit})
            self.assertNotIn("story 0", (root / "review.html").read_text())

    def test_structured_projection_and_missing_reference(self):
        inputs = fixture()
        cards = inputs["structured"]
        batch = assemble(inputs["dossier"], structured=cards)
        batch["candidates"][-1]["content"]["value"] = "changed"
        result = validate(batch, dossier=inputs["dossier"], structured=cards)
        self.assertEqual(9, len(result["candidates"]))
        self.assertEqual("rejected", result["audit"][0]["validation"]["status"])
        self.assertTrue(all(r["validation"]["status"] == "unresolved"
                            for r in validate(batch)["audit"]))
