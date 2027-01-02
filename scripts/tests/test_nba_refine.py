import json
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.research.nba import refine


class EditorialTests(unittest.TestCase):
    def setUp(self):
        self.row = dict(index=0, category="jersey", athleteId="x", text="NBA · Boston Celtics · #0",
                        source="https://example.org", note="private")
        self.template = "Who wore [C] for the [B] in the [A]?"
        self.batch = dict(subjects=[dict(id="x", name="Example Player")], candidates=[self.row], sharedSources={})

    def test_prompt_omits_private_fields(self):
        prompt = refine.packet([self.row])["prompt"]
        for value in ("private", "example.org", "Example Player"):
            self.assertNotIn(value, prompt)

    @patch("scripts.research.nba.refine.build_opener")
    def test_local_requires_one_string_per_clue(self, opener):
        client = opener.return_value
        client.open.side_effect = [
            io.BytesIO(b'{"models":[{"name":"test:local","size":2000000}]}'),
            io.BytesIO(json.dumps(dict(response=json.dumps({"0": self.template}))).encode())]
        response = refine.local("test:local", refine.packet([self.row])["prompt"])
        payload = json.loads(client.open.call_args.args[0].data)
        self.assertEqual(payload["format"]["properties"], {"0": {"type": "string"}})
        self.assertEqual(payload["format"]["required"], ["0"])
        self.assertFalse(payload["format"]["additionalProperties"])
        self.assertEqual(response["templates"]["0"], self.template)

    def test_substitution_preserves_original(self):
        key = refine.packet([self.row])["key"]
        replies = {key: dict(templates={"0": self.template}, inputTokens=23)}
        result = refine.compare(self.batch, replies, {})
        self.assertEqual(result["results"][0]["text"], "Who wore #0 for the Boston Celtics in the NBA?")
        self.assertEqual(result["results"][0]["original"], self.row)
        self.assertEqual(result["usage"][key]["inputTokens"], 23)
        self.row["text"] += "0"
        self.assertEqual(refine.compare(self.batch, replies, {})["results"][0]["status"], "pending")

    def test_rejected_templates(self):
        for bad in (None, "[A]", "[A][B][C][C]", "[A][B][C] 99", "Example [A][B][C]",
                    "Ace [A][B][C]", "[A][B][C] https://example.org"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                refine.render(self.row, bad, "Example Player", ["Ace"])

    def test_reject_timeline_reversal(self):
        row = dict(category="timeline", text="NBA seasons: Boston → Miami.")
        with self.assertRaises(ValueError):
            refine.render(row, "[B] [A]", "Example Player", [])

    def test_resume_after_interruption(self):
        self.batch["subjects"].append(dict(id="y", name="Someone Else"))
        self.batch["candidates"].append(dict(self.row, athleteId="y", index=1))
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            refine.write(root / "deterministic/drafts.json", refine.encode(self.batch))
            roster = root / "roster.json"
            roster.write_text("[]")
            with patch.object(refine, "ROSTER", roster), patch("sys.argv", ["refine", "--directory", folder,
                    "--ollama", "test:local"]), patch.object(refine, "local", side_effect=[
                        dict(templates={"0": self.template}), OSError("offline"),
                        dict(templates={"1": self.template})]) as model:
                with self.assertRaises(SystemExit):
                    refine.main()
                refine.main()
                self.assertEqual(model.call_count, 3)
                data = json.loads(next(root.glob("refined/*/comparison.json")).read_bytes())
                self.assertEqual([r["status"] for r in data["results"]], ["review", "review"])
