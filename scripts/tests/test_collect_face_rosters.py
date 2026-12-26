import importlib.util
from pathlib import Path
import unittest
from unittest.mock import patch
import tempfile
import json

spec = importlib.util.spec_from_file_location('collect_faces', Path(__file__).resolve().parents[1] / 'collect_face_rosters.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class CollectionTest(unittest.TestCase):
    def test_flat_and_grouped_rosters_preserve_identity_and_curated_answers(self):
        player = {'id': '23', 'displayName': 'Test Player', 'lastName': 'Player', 'headshot': {'href': 'https://example.com/23.png'}}
        team = {'displayName': 'Example', 'quizTeamId': 'nba-example'}
        previous = {'23': {'answers': ['Nickname'], 'isAllStar': True}}
        for athletes in [[player], [{'position': 'G', 'items': [player]}]]:
            result = module.normalize_roster({'athletes': athletes}, 'NBA', team, previous)
            self.assertEqual(result[0]['answers'], ['Nickname', 'Test Player', 'Player'])
            self.assertTrue(result[0]['isAllStar'])
            self.assertEqual(result[0]['teamId'], 'nba-example')

    def test_epl_numeric_ids_do_not_inherit_another_providers_answers(self):
        player = {'id': '1', 'displayName': 'ESPN Player', 'headshot': {'href': 'https://example.com/1.png'}}
        result = module.normalize_roster({'athletes': [player]}, 'EPL',
            {'displayName': 'Arsenal', 'quizTeamId': 'epl-arsenal'},
            {'1': {'answers': ['Unrelated FPL Player'], 'isAllStar': True}})
        self.assertEqual(result[0]['answers'], ['ESPN Player'])
        self.assertFalse(result[0]['isAllStar'])

    def test_missing_headshot_and_duplicate_players_fail(self):
        team = {'displayName': 'Example', 'quizTeamId': 'nba-example'}
        with self.assertRaises(ValueError):
            module.normalize_roster({'athletes': [{'id': '2', 'displayName': 'Missing'}]}, 'NBA', team, {})
        player = {'id': '2', 'displayName': 'Duplicate', 'headshot': {'href': 'https://example.com/2.png'}}
        with self.assertRaises(ValueError):
            module.normalize_roster({'athletes': [player, player]}, 'NBA', team, {})

    def test_wrong_provider_season_never_creates_draft(self):
        teams = {'sports': [{'leagues': [{'teams': [{'team': {'id': '1', 'displayName': 'Atlanta Hawks'}}]}]}]}
        with tempfile.TemporaryDirectory() as folder, patch.object(module, 'fetch', side_effect=[teams, {'season': {'year': 2026}}]):
            with self.assertRaisesRegex(ValueError, 'refusing stale data'):
                module.collect('NBA', 2026, Path(folder))
            self.assertFalse(list(Path(folder).rglob('players.draft.json')))

    def test_success_is_staged_with_provenance_and_not_published(self):
        teams = {'sports': [{'leagues': [{'teams': [{'team': {'id': '1', 'displayName': 'Atlanta Hawks'}}]}]}]}
        roster = {'season': {'year': 2027}, 'athletes': [{'id': '999999', 'displayName': 'New Player', 'headshot': {'href': 'https://example.com/new.png'}}]}
        with tempfile.TemporaryDirectory() as folder, patch.object(module, 'fetch', side_effect=[teams, roster]), patch.object(module.time, 'sleep'):
            self.assertEqual(module.collect('NBA', 2026, Path(folder)), 1)
            data = json.loads((Path(folder) / '2026/nba/provenance.json').read_text())
            self.assertEqual(data['status'], 'needs-review')
            self.assertTrue(data['teams'][0]['seasonConfirmed'])
            players = json.loads((Path(folder) / '2026/nba/players.draft.json').read_text())
            self.assertFalse(players[0]['isAllStar'])


if __name__ == '__main__':
    unittest.main()
