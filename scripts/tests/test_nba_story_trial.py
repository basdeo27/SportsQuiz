import unittest
from scripts.research.nba.story_trial import anonymize, editorial_flags, retry


class StoryTrialTests(unittest.TestCase):
    def test_masks_institution_and_name(self):
        self.assertEqual(anonymize("Michael Jordan Clinic and Jordan", "Michael Jordan"),
                         "the athlete Clinic and the athlete")
        self.assertEqual(anonymize("O’Neal", "Shaquille O'Neal"), "the athlete")

    def test_number_is_not_an_amount(self):
        self.assertIn("Check amount and qualifier", editorial_flags("He gave $23 million", "23 charities"))
        self.assertIn("Check amount and qualifier", editorial_flags("From $1 million", "less than $1 million"))

    def test_format_retry_separate_key(self):
        k, p = retry("a", "example")
        self.assertNotEqual(k, "a")
        self.assertTrue(p.startswith("example"))
