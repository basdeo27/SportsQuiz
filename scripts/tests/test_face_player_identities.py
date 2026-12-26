import importlib.util
import json
from copy import deepcopy
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('face_identity_import', ROOT / 'scripts/import_face_roster_research.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class FaceIdentityTest(unittest.TestCase):
    def setUp(self):
        self.registry = json.loads((ROOT / 'assets/face-rosters/identities/mlb.json').read_text())
        self.old = json.loads((ROOT / 'src/main/resources/data/faces/mlb.json').read_text())
        self.ids = {p['id'] for p in self.old}

    def test_reviewed_additions_keep_provider_ids_distinct_and_metadata_out_of_quiz_data(self):
        players = module.reviewed_identity_players(self.registry, 'MLB', self.ids)
        self.assertEqual(len(players), 246)
        self.assertEqual(len({p['id'] for p in players}), 246)
        self.assertFalse(self.ids & {p['id'] for p in players})
        self.assertTrue(all(set(p) == {'id', 'name', 'answers', 'headshotUrl', 'isAllStar'} for p in players))
        self.assertEqual(sum(p['isAllStar'] for p in players), 12)

    def test_mlb_profile_must_match_portrait(self):
        entry = next(e for e in self.registry['entries']
                     if e['verification']['profileUrl'].startswith('https://www.mlb.com/player/'))
        entry['verification']['profileUrl'] = 'https://www.mlb.com/player/wrong-player-000000'
        with self.assertRaisesRegex(ValueError, 'different IDs'):
            module.reviewed_identity_players(self.registry, 'MLB', self.ids)

    def test_registry_cannot_overwrite_an_archived_identity(self):
        with self.assertRaisesRegex(ValueError, 'overwrite or duplicate'):
            module.reviewed_identity_players(self.registry, 'MLB', self.ids | {'5265417'})

    def test_wrong_profile_photo_association_is_rejected_even_without_an_archive_collision(self):
        entry = deepcopy(next(e for e in self.registry['entries'] if e['player']['id'] == '5265417'))
        entry['player'].update(id='33247', name='Gerrit Cole', headshotUrl='https://a.espncdn.com/i/headshots/mlb/players/full/33247.png')
        entry['verification'].update(providerId='33247', sourcePlayerName='Gerrit Cole',
            observedImageUrl=entry['player']['headshotUrl'], profileUrl='https://www.espn.com/mlb/player/_/id/32081/gerrit-cole')
        self.registry['entries'] = [entry]
        with self.assertRaisesRegex(ValueError, 'different IDs'):
            module.reviewed_identity_players(self.registry, 'MLB', set())
        entry['verification']['profileUrl'] = 'https://www.espn.com/mlb/team/roster/_/name/nyy'
        entry['verification'].pop('identitySourceUrl')
        with self.assertRaisesRegex(ValueError, 'independent player-ID evidence'):
            module.reviewed_identity_players(self.registry, 'MLB', set())

    def test_unreviewed_portraits_and_guessed_replacements_fail_validation(self):
        bad = deepcopy(self.registry)
        bad['entries'][0]['verification']['method'] = 'guessed-url'
        with self.assertRaisesRegex(ValueError, 'source evidence'):
            module.reviewed_identity_players(bad, 'MLB', self.ids)
        bad = deepcopy(self.registry)
        bad['entries'][0]['player']['headshotUrl'] += '?different=true'
        with self.assertRaisesRegex(ValueError, 'source evidence'):
            module.reviewed_identity_players(bad, 'MLB', self.ids)

    def test_new_difficulty_eligibility_requires_its_own_source(self):
        bad = deepcopy(self.registry)
        entry = next(e for e in bad['entries'] if e['player']['isAllStar'])
        entry['verification'].pop('eligibilitySourceUrl')
        with self.assertRaisesRegex(ValueError, 'eligibility evidence'):
            module.reviewed_identity_players(bad, 'MLB', self.ids)

    def test_pitcher_and_infielder_with_same_name_keep_separate_faces(self):
        identities = module.load_identities('MLB')
        self.assertEqual(next(p for p in identities if p['id'] == '38851')['name'], 'Jose Fermin')
        self.assertEqual(next(p for p in identities if p['id'] == '5265417')['name'], 'José Fermín')
        research = json.loads((ROOT / 'assets/face-rosters/research/2026/mlb-roster-research.json').read_text())
        teams = json.loads((ROOT / 'src/main/resources/data/logos/mlb.json').read_text())
        players, _ = module.build_import(research, identities, teams)
        fielder = next(p for p in players if p['id'] == '38851')
        pitcher = next(p for p in players if p['id'] == '5265417')
        self.assertEqual(fielder['team'], 'St. Louis Cardinals')
        self.assertEqual(pitcher['team'], 'Los Angeles Angels')
        self.assertNotEqual(fielder['headshotUrl'], pitcher['headshotUrl'])


if __name__ == '__main__':
    unittest.main()
