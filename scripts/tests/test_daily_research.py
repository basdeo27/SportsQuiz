import io
import json
import os
import unittest
from unittest.mock import patch

from scripts.research import main
from scripts.research.config import ANTHROPIC_MODEL


class DailyResearchTest(unittest.TestCase):
    job = dict(athletes=[dict(id="1", name="Example Player")], resumeAt=1, hintsPerAthlete=3)

    @patch.dict(os.environ, ANTHROPIC_API_KEY="test")
    @patch.object(main.provider, "urlopen")
    def test_offline_even_with_key(self, send):
        hints = list(main.candidates(self.job))
        send.assert_not_called()
        self.assertEqual([1, 2], [hint["index"] for hint in hints])
        self.assertTrue(all("Mock" in hint["text"] for hint in hints))

    @patch.dict(os.environ, ANTHROPIC_API_KEY="test")
    @patch.object(main.provider, "urlopen")
    @patch("sys.stdin", new_callable=lambda: io.StringIO("approved\n"))
    @patch("sys.stdout", new_callable=io.StringIO)
    def test_only_search_sources_and_preserve_partial_result(self, output, commands, send):
        source = "https://example.org/report"
        lines = [json.dumps(dict(category="moment", note="Game 1", text="A playoff goal", source=source)),
                 json.dumps(dict(category="image", note="Game 2", text="A comeback", source="https://unverified.example"))]
        blocks = [dict(type="web_search_tool_result", content=[dict(type="web_search_result", url=source)]),
                  dict(type="text", text="\n".join(lines))]
        usage = dict(input_tokens=100, output_tokens=20, server_tool_use=dict(web_search_requests=1))
        send.return_value = io.BytesIO(json.dumps(dict(content=blocks, usage=usage)).encode())
        hints = main.candidates(self.job, live=True)
        self.assertEqual(next(hints), dict(index=1, athleteId="1", category="moment", note="Game 1", text="A playoff goal", source=source))
        self.assertEqual(list(hints), [dict(index=2, athleteId="1", shortfall=1)])
        send.assert_called_once()
        self.assertEqual([json.loads(line) for line in output.getvalue().splitlines()],
                         [{"budget": "reserve", "model": ANTHROPIC_MODEL}, {"budget": "usage", "usage": usage}])
        self.assertEqual(json.loads(send.call_args.args[0].data)["tools"][0]["max_uses"], 1)
        self.assertEqual(json.loads(send.call_args.args[0].data)["model"], ANTHROPIC_MODEL)
        self.assertEqual(send.call_args.args[0].get_header("X-api-key"), "test")

    @patch.dict(os.environ, ANTHROPIC_API_KEY="test")
    @patch.object(main.provider, "urlopen")
    def test_no_network_without_reservation(self, send):
        with patch("sys.stdin", io.StringIO("")), patch("sys.stdout", io.StringIO()):
            with self.assertRaises(RuntimeError):
                next(main.candidates(self.job, live=True))
            with self.assertRaises(ValueError):
                main.provider.search("x" * 4097)
        send.assert_not_called()

    def test_unknown_format_cannot_trigger_paid_research(self):
        spec = dict(contentType="athlete_hint", topic="nhl", schemaVersion=2)
        with patch.object(main.provider, "search") as search:
            with self.assertRaises(ValueError):
                list(main.candidates(dict(self.job, format=spec), live=True))
            search.assert_not_called()

    def test_other_format_needs_no_athlete_fields(self):
        spec = dict(contentType="question", topic="history", schemaVersion=1)
        def fixture(job, search):
            yield {"index": job["resumeAt"], "text": "Example question"}
        with patch.dict(main.HANDLERS, {("question", "history", 1): fixture}):
            result = list(main.candidates(dict(format=spec, resumeAt=0)))
        self.assertEqual(result, [{"index": 0, "text": "Example question"}])

    def test_search_uses_each_players_league(self):
        url = "https://example.org/story"
        leagues = ["nhl", "nba", "mlb", "nfl", "epl"]
        for topic in leagues + ["all"]:
            expected = leagues if topic == "all" else [topic]
            players = [dict(id=f"{league}:1" if topic == "all" else "1", name="Example Player")
                       for league in expected]
            job = dict(athletes=players, resumeAt=0, hintsPerAthlete=1,
                       format=dict(contentType="athlete_hint", topic=topic, schemaVersion=1))
            with patch.object(main.provider, "search", return_value=(
                    json.dumps(dict(category="moment", note="Game 3", text="A memorable moment", source=url)), {url})) as search:
                hints = list(main.candidates(job, live=True))
                self.assertEqual([h["athleteId"] for h in hints], [p["id"] for p in players])
                for call, league in zip(search.call_args_list, expected):
                    self.assertIn(f"Research {league.upper()} player", call.args[0])
