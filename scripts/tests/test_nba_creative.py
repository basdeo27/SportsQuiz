import unittest

from scripts.research.nba.creative import Paragraphs, issues, request, select
from scripts.research.creative_review import page


class CreativeTests(unittest.TestCase):
    def setUp(self):
        self.article = dict(paragraphs=["He was awarded an Ed.D. degree in education from a local university.",
                                        "He started a record label in 2010. He also played the piano."],
                            source={"url": "https://example.org"})
        self.facts = select(self.article, (["degree in education"], ["record label"]))

    def test_paragraphs_skip_references(self):
        parser = Paragraphs()
        parser.feed("<p>He played the <b>piano</b><sup>[10]</sup> and composed a song for the event.</p>")
        self.assertEqual(parser.rows, ["He played the piano and composed a song for the event."])

    def test_passage_scope(self):
        self.assertIn("Ed.D.", self.facts["story1"]["excerpt"])
        self.assertNotIn("piano", self.facts["image1"]["excerpt"])
        prompt, schema = request(self.facts, "image")
        self.assertNotIn("education", prompt)
        self.assertEqual(schema["required"], ["image1"])

    def test_reject_missing_ambiguous_and_repeated_passages(self):
        for topics in [(["unknown"], []), (["He"], []), (["piano"], ["record label"])]:
            with self.assertRaises(ValueError):
                select(self.article, topics)

    def test_flags(self):
        previous = []
        def check(text):
            return issues(text, self.facts["image1"], dict(name="Test Person", espnId="1966"), [], previous)
        self.assertIn("Possible answer disclosure", check("LBJ with headphones"))
        self.assertIn("Source wording overlap", check("He started a record label in 2010."))
        self.assertIn("Unsupported number", check("In 2011 the logo was red"))
        self.assertIn("Check visual spoiler", check("A handwritten note"))
        self.assertIn("Similar to another clue", check("A handwritten note"))
        self.assertTrue(check(None))

    def test_review_escapes_content(self):
        row = dict(athlete="A", text="<script>bad()</script>", category="story", flags=[],
                   evidence=self.facts["story1"], status="review")
        self.assertNotIn("<script>bad()", page(dict(model="local", candidates=[row])))
