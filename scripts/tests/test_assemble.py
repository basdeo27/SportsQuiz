import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from scripts.research.assemble import assemble
from scripts.research.creative_review import page
from scripts.research.drafts import export


def fixture():
    athlete = "nba:41"
    url = "https://example.test/report"
    dossier = dict(stableId=athlete, identity=dict(stable_id=athlete, canonical_name="Jordan Smith"))
    dossier["moments"] = [dict(date=f"2020-01-0{i}", opponent="Visitors", decisiveAction="Winner",
                               soundCue="Listen for commentary", source=url, evidenceId=str(i))
                          for i in range(1, 6)]
    quotes = {key: [dict(stableId=athlete, text=f"{key} quote {i}", sourceId="press",
                         url=url, flags=[], speaker="<private>", retrievedAt="first")
                    for i in range(6)] for key in ("by", "about")}
    cards = [dict(category=k, athleteId=athlete, dailyHint=dict(type="TEXT", value=k),
                  sources=dict(report=dict(url=url)), evidence=dict(year=2020))
             for k in ("jersey", "season_stats", "timeline", "game_stats", "trophies")]
    rows = [dict(category=k, text=f"{k} {i}", difficulty="medium", connection="context",
                 evidenceIds=[str(i)], evidence=dict(excerpt="passage", source=dict(url=url)))
            for k in ("story", "image") for i in range(5)]
    return dict(dossier=dossier, quotes=quotes, structured=(cards, {}),
                creative=dict(stableId=athlete, candidates=rows, gaps=[]),
                social=dict(brief="Recreate a post", private=dict(source=url, evidenceId="post")))


class ReviewTest(unittest.TestCase):
    def test_complete_private_package(self):
        batch = assemble(**fixture())
        keys = "quote_about quote_by moment season_stats game_stats image jersey trophies timeline social story".split()
        expected = [k for k, n in zip(keys, [5, 5, 5, 1, 1, 5, 1, 1, 1, 1, 5]) for _ in range(n)]
        rows = batch["candidates"]
        self.assertEqual(expected, [r["category"] for r in rows])
        self.assertEqual(31, len({r["id"] for r in rows}))
        self.assertTrue(all(r["difficulty"] and r["evidence"] for r in rows))
        self.assertEqual([], batch["gaps"])
        with TemporaryDirectory() as directory:
            root = Path(directory)
            export(batch, root)
            self.assertFalse((root / "daily-hints.json").exists())
            html = (root / "review.html").read_text()
            self.assertIn("&lt;private&gt;", html)
            self.assertNotIn("<private>", html)
            self.assertEqual(html, page(json.loads((root / "drafts.json").read_text())))

    def test_sparse(self):
        inputs = fixture()
        dossier = inputs["dossier"]
        del dossier["moments"]
        quote = inputs["quotes"]["about"][0]
        batch = assemble(dossier, quotes=dict(about=[quote, quote, dict(quote, text="Other", url="")]),
                         social=dict(gap="No supported post"))
        self.assertEqual(1, len(batch["candidates"]))
        gaps = {g["category"]: g for g in batch["gaps"]}
        self.assertEqual(30, sum(g["missing"] for g in gaps.values()))
        self.assertEqual(4, gaps["quote_about"]["missing"])
        self.assertEqual("missing evidence", gaps["quote_about"]["reason"])
        self.assertEqual("unattempted", gaps["moment"]["reason"])
        self.assertIn("No supported post", page(batch))

    def test_rerun(self):
        inputs = fixture()
        before = assemble(**inputs)
        first = before["candidates"][0]
        first.update(decision="approved", position=2, notes="checked")
        quotes = inputs["quotes"]["about"]
        quotes[0], quotes[1] = quotes[1], quotes[0]
        quotes[1]["retrievedAt"] = "second"
        after = assemble(**inputs, previous=before)
        self.assertEqual("approved", after["candidates"][1]["decision"])
        self.assertEqual(2, after["candidates"][1]["position"])
        quotes[1]["text"] = "Rewritten"
        changed = assemble(**inputs, previous=after)["candidates"][1]
        self.assertNotEqual(first["id"], changed["id"])
        self.assertNotIn("decision", changed)

    def test_legacy_export(self):
        hint = dict(type="TEXT", value="Clue")
        with TemporaryDirectory() as directory:
            root = Path(directory)
            export(dict(subjects=[dict(id="a")], candidates=[dict(athleteId="a", dailyHint=hint)]), root)
            self.assertEqual({"a": [hint]}, json.loads((root / "daily-hints.json").read_text()))
