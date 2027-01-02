import unittest

from scripts.research.classify import classify_passages
from scripts.research.social import social_brief


class SocialTests(unittest.TestCase):
    def setUp(self):
        self.url = "https://fixture.example/report"
        self.row = dict(stableId="nba:1", sourceId="report", sha256="abc", url=self.url,
                        start=0, text='Alex Lake posted a night-night celebration on Instagram '
                        'on 2024-02-29 according to @Reporter. Caption “Lake wins again!”')
        self.row["end"] = len(self.row["text"])
        self.data = dict(identity=dict(canonical_name="Alex Lake", aliases=["Ace"]),
                         stableId="nba:1", passages=[self.row],
                         sources=[dict(self.row, sourceType="profile")])
        self.data.update(classify_passages(self.data))
        self.review = dict(evidenceId=self.data["leads"][0]["evidenceId"],
                           platform="Instagram", date="2024-02-29", attribution="@Reporter")

    def test_one_original_recreation_with_private_citation(self):
        review = dict(self.review, brief="@Reporter Alex Lake wins again!")
        result = social_brief(self.data, [review, review])
        self.assertEqual(result["private"], dict(self.review, source=self.url, connection="sleep"))
        self.assertIn("pillow", result["brief"])
        self.assertNotRegex(result["brief"], r"(?i)@|reporter|alex|lake|wins|instagram|2024|night-night")

    def test_missing_or_unmatched_provenance(self):
        for key in self.review:
            with self.subTest(key=key):
                self.assertIn("gap", social_brief(self.data, [dict(self.review, **{key: "missing"})]))
        self.row.pop("url")
        self.assertIn("gap", social_brief(self.data, [self.review]))

    def test_undocumented_meme(self):
        self.row["text"] = self.row["text"].replace("night-night celebration", "meme")
        self.assertIn("gap", social_brief(self.data, [dict(self.review, connection="sleep")]))

    def test_negated_or_unrelated_motif(self):
        original = self.row["text"]
        for replacement in ("never posted a night-night", "posted a video. Another player's night-night"):
            self.row["text"] = original.replace("posted a night-night", replacement)
            self.assertIn("gap", social_brief(self.data, [self.review]))

    def test_unverified_and_alias_leaks(self):
        self.data["identity"]["aliases"] = ["Moon"]
        self.assertIn("gap", social_brief(self.data, [self.review]))
        self.data["identity"]["aliases"] = []
        self.data["leads"][0]["claimType"] = "unverified"
        self.assertIn("gap", social_brief(self.data, [self.review]))

    def test_same_source_or_reworded_image(self):
        for image in (dict(evidenceIds=[self.review["evidenceId"]]),
                      dict(connection="The sleeping pose"), dict(text="A stack of pillows")):
            self.assertIn("gap", social_brief(self.data, [self.review], [image]))
        self.assertIn("brief", social_brief(self.data, [self.review], [dict(text="An arrow")]))
