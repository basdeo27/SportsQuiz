import json
import unittest

from scripts.research.athlete_hints import candidates, CATEGORIES


URL = "https://example.org/profile"


def option(kind, text, source=URL):
    return json.dumps(dict(category=kind, text=text, note="Interview, 2024", source=source))


class ResearchCategories(unittest.TestCase):
    def test_all_ten_categories_with_a_single_call(self):
        job = dict(athletes=[dict(id="1", name="Example Player")], resumeAt=0, hintsPerAthlete=10)
        calls = []

        def search(prompt):
            calls.append(prompt)
            examples = [
                '“He saw the pass before anyone else.”', '“I practised on the frozen lake.”',
                "Overtime winner in the 2018 final", "2017–18 regular season, 32 goals and 44 assists",
                "May 4, 2018 vs Boston, 2 goals and 1 assist in a 4–2 win",
                "A frozen lake at dusk", "#12 for Toronto in 2018", "Two league titles by 2019",
                "Toronto (2015–18), Dallas (2018–20)", "Recreate a viral skate-lacing challenge",
            ]
            return "\n".join(map(option, CATEGORIES, examples)), {URL}

        result = list(candidates(job, search))
        self.assertEqual(len(calls), 1)
        self.assertLess(len(calls[0].encode()), 4096)
        self.assertEqual([item["category"] for item in result], list(CATEGORIES))
        for key in CATEGORIES:
            self.assertIn(key + ":", calls[0])

    def test_one_empty_athlete_and_one_partial_do_not_abort_remaining_players(self):
        job = dict(athletes=[dict(id=str(i), name="José Test") for i in range(3)],
                   resumeAt=0, hintsPerAthlete=2)
        replies = iter([
            "no usable data",
            "\n".join(["{bad", option("moment", "In the final seconds"),
                       option("game_stats", "Scored 2 goals"), option("season_stats", "2018 season"),
                       option("image", "Invalid \ud800"),
                       option("moment", "Another play"), option("image", "In the final seconds!"),
                       option("image", "JOSE's hometown"), option("jersey", "Test, #22"),
                       option("social", "Unverified trend", "https://unverified.example"),
                       option("quote_by", "Not a direct quotation")]),
            "[" + option("jersey", "#12 in 2019") + "," + option("image", "A mountain") + "]"
        ])
        result = list(candidates(job, lambda _: (next(replies), {URL})))
        self.assertEqual([row.get("shortfall") for row in result], [2, None, 1, None, None])
        saved = [r for r in result if "shortfall" not in r]
        self.assertEqual([r["index"] for r in saved], [0, 1, 2])
        self.assertEqual([r["athleteId"] for r in saved], ["1", "2", "2"])

    def test_resume_keeps_dense_indices_and_skips_prior_categories(self):
        job = dict(athletes=[dict(id=str(i), name="Example Player") for i in range(2)],
                   resumeAt=3, candidateIndex=1, hintsPerAthlete=2,
                   partialHints=[dict(category="moment", text="A save")])
        answer = "\n".join([option("moment", "A goal"), option("image", "A lighthouse")])
        result = list(candidates(job, lambda _: (answer, {URL})))
        self.assertEqual(len(result), 1)
        self.assertEqual((result[0]["index"], result[0]["category"]), (1, "image"))


class DossierTests(unittest.TestCase):
    def setUp(self):
        from pathlib import Path
        self.guide = (Path(__file__).resolve().parents[2] /
                      "src/main/resources/research/research-specification.md").read_text()
        self.job = dict(athletes=[dict(id="nba:1", name="Example Player")], format=dict(topic="all"),
                        guide=self.guide, completedSubjects=0, candidateIndex=0, partialHints=[], gaps={},
                        plans={"nba:1": {"story": 3, "quote_by": 1}})

    def test_calls_follow_guide_and_resume_only_missing(self):
        self.job.update(candidateIndex=1, gaps={"nba:1": {"quote_by": 1}},
                        partialHints=[dict(category="story", text="First fact")])
        prompts = []

        def search(prompt):
            prompts.append(prompt)
            return "\n".join(json.dumps(dict(category="story", text=text, source=URL, note="Evidence",
                                             difficulty="Hard")) for text in
                             ["First fact", "Second fact", "Second fact", "Third fact", "Fourth fact"]), {URL}

        rows = list(candidates(self.job, search))
        self.assertEqual([r["text"] for r in rows], ["Second fact", "Third fact"])
        self.assertEqual([r["index"] for r in rows], [1, 2])
        self.assertEqual(len(prompts), 1)
        self.assertIn("story: up to 2", prompts[0])
        self.assertIn("rodeo", prompts[0])
        self.assertIn("Paris Olympics", prompts[0])
        self.assertNotIn("quote_by:", prompts[0])

    def test_each_gap_is_checkpointed(self):
        rows = list(candidates(self.job, lambda prompt: ("[]", set())))
        self.assertEqual([(r["category"], r["shortfall"]) for r in rows], [("quote_by", 1), ("story", 3)])

    def test_every_category_fits_prompt_limits(self):
        from scripts.research.athlete_hints import DOSSIER_KEYS, LEAGUES, requests_for
        for league in LEAGUES:
            for count in (1, 5):
                plan = dict.fromkeys(DOSSIER_KEYS, count)
                chunks = list(requests_for(self.guide, league, "Long Name " * 8, plan))
                self.assertEqual({k: n for part, _ in chunks for k, n in part.items()}, plan)
                for part, prompt in chunks:
                    self.assertLessEqual(len(prompt.encode()), 4096)
                    self.assertLessEqual(sum(part.values()), 8)
