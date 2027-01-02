import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock

from scripts.research.passages import extract_passages
from scripts.research.snapshots import collect
from scripts.research.sources import Sources
from scripts.tests.test_snapshots import PLAYER, PROFILE, response


RECORD = dict(url=PROFILE, sourceId="profile", sha256="digest")


class PassageTests(unittest.TestCase):
    def test_league_snapshot_round_trip_and_replay(self):
        excerpt = "Jordan <b>Smith</b> may not have played for A &amp; B."
        page = ("<main>é\r\n<p>Before.</p>\n" + f"<p>{excerpt}</p>" * 2 + "<p>After.</p></main>")
        fetch = Mock(side_effect=[response(), response(page.encode("utf-8-sig"))])
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            result = collect(Sources(path, transport=fetch), PLAYER)
            replay = collect(Sources(path, offline=True, transport=fetch), PLAYER)
            self.assertEqual(result, replay)
            first, second = result["passages"]
            source, = result["sources"]
            cached = (path / source["sha256"]).read_bytes().decode("utf-8-sig")
            for row in (first, second):
                self.assertEqual(row["sourceId"], source["sourceId"])
                self.assertEqual(row["sha256"], source["sha256"])
                self.assertEqual(row["excerpt"], excerpt)
                self.assertEqual(cached[row["start"]:row["end"]], excerpt)
                self.assertEqual(row["text"], "Jordan Smith may not have played for A & B.")
            self.assertLess(first["end"], second["start"])
            self.assertEqual(first["before"], "Before.")
            self.assertEqual(second["after"], "After.")

    def test_empty_page_records_gap(self):
        for body in (b"", b"<main></main>"):
            with self.subTest(body=body):
                self.check_gap(body)

    def check_gap(self, body):
        fetch = Mock(side_effect=[response(), response(body)])
        with tempfile.TemporaryDirectory() as directory:
            result = collect(Sources(Path(directory), transport=fetch), PLAYER)
        self.assertEqual(result["passages"], [])
        self.assertTrue(any(PROFILE in gap for gap in result["gaps"]))

    def test_biography_noise_and_fragments(self):
        noise = "<p>Jordan Smith never played for that team.</p>"
        page = "".join(f"<{tag}>{noise}</{tag}>" for tag in ("nav", "menu", "script", "aside"))
        page += f'<div role="navigation">{noise}</div><div hidden>{noise}</div>'
        page += ("<p>Jordan Smith may have joined</p><p>Jordan Smith highlights.</p>"
                 "<p>Jordan Smith Jones was born in London.</p>"
                 "<p>Jordan Smith: I was there.<br>Alex Smith: I won.</p>"
                 "<p>Jordan Smithson was born in London.</p>"
                 "<p>Alex Smith played against Jordan Smith.</p>"
                 "<p>Jordan Smith was born in London.</p>")
        row, = extract_passages(page, PLAYER, RECORD)
        self.assertEqual(row["excerpt"], "Jordan Smith was born in London.")

    def test_interview_reordering_never_inherits_speaker(self):
        player = replace(PLAYER, aliases=("Jordy Smith", "Smith"))
        answer = "<blockquote><strong>Jordy Smith:</strong> I did not expect to win.</blockquote>"
        other = ("<h2>Jordan Smith</h2><p>I won every game that year.</p>"
                 "<p>Smith: I won every game that year.</p>"
                 "<p>Alex Smith: I trained with Jordan Smith.</p>")
        for page in (other + answer, answer + other):
            row, = extract_passages(page, player, RECORD)
            self.assertEqual(row["stableId"], player.stable_id)
            self.assertEqual(row["text"], "Jordy Smith: I did not expect to win.")
