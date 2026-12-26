import importlib.util
import json
from copy import deepcopy
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('import_face_research', ROOT / 'scripts/import_face_roster_research.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class ImportResearchTest(unittest.TestCase):
    def setUp(self):
        self.identities = [dict(id='1', name='Jimmy Butler III', team='Old Team', teamId='old',
                               headshotUrl='https://example.com/1.png', answers=['Jimmy Butler III', 'Butler'],
                               isAllStar=True)]
        self.teams = [dict(id='nba-example', name='Example'), dict(id='nba-other', name='Other')]
        self.research = dict(year=2026, league='NBA', season='2026–27', researchedOn='2026-12-23',
                             scope='Fixture snapshot', teams=[dict(team='Example', source='https://example.com/roster',
                             sourceRosterUpdated='2026-12-20', players=['Jimmy Butler III', 'New Rookie'])])

    def test_membership_changes_but_identity_answers_and_difficulty_are_preserved(self):
        original = deepcopy(self.identities)
        players, report = module.build_import(self.research, self.identities, self.teams)
        self.assertEqual(players[0]['teamId'], 'nba-example')
        self.assertTrue(players[0]['isAllStar'])
        self.assertEqual(players[0]['headshotUrl'], original[0]['headshotUrl'])
        self.assertEqual(self.identities, original)
        self.assertEqual(report['teams'][0]['pendingIdentityAndHeadshot'], ['New Rookie'])
        self.assertEqual(report['sourceRosterCount'], 2)
        self.assertEqual(report['importedCount'], 1)

    def test_explicit_name_variants_add_an_answer_without_guessing_identity(self):
        self.research['teams'][0]['players'] = ['Jimmy Butler']
        players, report = module.build_import(self.research, self.identities, self.teams)
        self.assertEqual(players, [])
        self.research['identityOverrides'] = {'Jimmy Butler': dict(id='1', expectedName='Jimmy Butler III', reason='Short form')}
        players, report = module.build_import(self.research, self.identities, self.teams)
        self.assertIn('Jimmy Butler', players[0]['answers'])
        self.assertIn('Butler', players[0]['answers'])

    def test_ambiguous_names_remain_unpublished(self):
        self.identities.append(dict(self.identities[0], id='2', name='Other Person', answers=['Butler']))
        self.research['teams'][0]['players'] = ['Butler']
        players, report = module.build_import(self.research, self.identities, self.teams)
        self.assertEqual(players, [])
        self.assertEqual(report['teams'][0]['pendingDetails'][0]['reason'], 'ambiguous identity')

    def test_source_player_cannot_appear_on_two_teams(self):
        self.research['teams'].append(dict(self.research['teams'][0], team='Other'))
        with self.assertRaisesRegex(ValueError, 'more than one team'):
            module.build_import(self.research, self.identities, self.teams)

    def test_two_names_cannot_silently_assign_one_id_twice(self):
        self.research['teams'][0]['players'] = ['Jimmy Butler III', 'Butler']
        with self.assertRaisesRegex(ValueError, 'more than one team'):
            module.build_import(self.research, self.identities, self.teams)

    def test_invalid_metadata_and_overrides_fail_before_import(self):
        cases = []
        changed = deepcopy(self.research); changed['year'] = 2025; cases.append(changed)
        changed = deepcopy(self.research); changed['teams'][0]['team'] = 'Unknown'; cases.append(changed)
        changed = deepcopy(self.research); changed['teams'][0]['sourceRosterUpdated'] = '2027-01-01'; cases.append(changed)
        changed = deepcopy(self.research); changed['identityOverrides'] = {'Unused Name': {'id': '1'}}; cases.append(changed)
        changed = deepcopy(self.research); changed['teams'][0]['players'] = ['Jimmy Butler']; changed['identityOverrides'] = {
            'Jimmy Butler': dict(id='1', expectedName='Somebody Else', reason='Incorrect override')}; cases.append(changed)
        for research in cases:
            with self.subTest(research=research), self.assertRaises(ValueError):
                module.build_import(research, self.identities, self.teams)

    def test_bundled_nba_research_reproduces_playable_data_and_coverage(self):
        research = json.loads((ROOT / 'assets/face-rosters/research/2026/nba-roster-research.json').read_text())
        faces = ROOT / 'src/main/resources/data/faces'
        players, report = module.build_import(research, module.load_identities('NBA'),
            json.loads((ROOT / 'src/main/resources/data/logos/nba.json').read_text()))
        self.assertEqual(players, json.loads((faces / '2026/nba.json').read_text()))
        saved = json.loads((faces / '2026/provenance.json').read_text())['leagues']['NBA']
        self.assertEqual(saved.pop('identityRegistry'), 'assets/face-rosters/identities/nba.json')
        self.assertEqual(report, saved)
        self.assertEqual(report['researchedTeamCount'], 30)
        self.assertEqual(len(players), 527)
        self.assertEqual(len({p['headshotUrl'] for p in players}), 527)
        self.assertEqual(sum(p['id'].startswith('nba-') for p in players), 92)
        self.assertIn('Christian Anderson Jr.', next(p['answers'] for p in players if p['id'] == 'nba-1643515'))
        self.assertEqual(sum(len(t['pendingIdentityAndHeadshot']) for t in report['teams']), 0)
        # A stale July Utah table listed these players; the current December table does not.
        utah = next(t for t in research['teams'] if t['team'] == 'Utah Jazz')
        self.assertNotIn('Cody Williams', utah['players'])
        self.assertNotIn('John Konchar', utah['players'])
        self.assertIn('Josh Green', utah['players'])

    def test_nba_profile_cannot_reference_another_player(self):
        registry = json.loads((ROOT / 'assets/face-rosters/identities/nba.json').read_text())
        verification = registry['entries'][0]['verification']
        verification['profileUrl'] = verification['imageSourceUrl'] = registry['entries'][1]['verification']['profileUrl']
        with self.assertRaisesRegex(ValueError, 'NBA profile and portrait'):
            module.reviewed_identity_players(registry, 'NBA', set())

    def test_same_name_players_use_team_qualified_identity_overrides(self):
        self.identities.append(dict(self.identities[0], id='2'))
        self.research['teams'] = [dict(self.research['teams'][0], players=['Jimmy Butler III']),
                                 dict(self.research['teams'][0], team='Other', players=['Jimmy Butler III'])]
        self.research['identityOverrides'] = {
            'Example::Jimmy Butler III': dict(id='1', expectedName='Jimmy Butler III', reason='First person'),
            'Other::Jimmy Butler III': dict(id='2', expectedName='Jimmy Butler III', reason='Different person')}
        players, _ = module.build_import(self.research, self.identities, self.teams)
        self.assertEqual({p['id'] for p in players}, {'1', '2'})

    def test_withheld_homonym_never_inherits_a_known_persons_photo(self):
        self.research['teams'][0]['players'] = ['Jimmy Butler III']
        self.research['teams'][0]['withheldPlayers'] = {
            'Jimmy Butler III': dict(reason='Different person with same name', source='https://example.com/identity')}
        players, report = module.build_import(self.research, self.identities, self.teams)
        self.assertEqual(players, [])
        self.assertEqual(report['teams'][0]['pendingDetails'][0]['reason'], 'Different person with same name')

    def test_renamed_team_keeps_existing_id_and_roster_date_basis(self):
        roster = self.research['teams'][0]
        roster.update(team='Renamed', teamId='nba-example', players=['Jimmy Butler III'],
                      sourceRosterDate='2026-10-03', sourceRosterDateBasis='First postseason game')
        del roster['sourceRosterUpdated']
        players, report = module.build_import(self.research, self.identities, self.teams)
        self.assertEqual((players[0]['team'], players[0]['teamId']), ('Renamed', 'nba-example'))
        self.assertEqual(report['teams'][0]['sourceRosterDate'], '2026-10-03')
        self.assertNotIn('sourceRosterUpdated', report['teams'][0])

    def test_epl_squads_use_profile_codes_and_accept_display_names(self):
        research = json.loads((ROOT / 'assets/face-rosters/research/2026/epl-roster-research.json').read_text())
        data = ROOT / 'src/main/resources/data'
        identities = module.load_identities('EPL')
        teams = json.loads((data / 'logos/epl.json').read_text())
        players, report = module.build_import(research, identities, teams)
        self.assertEqual(players, json.loads((data / 'faces/2026/epl.json').read_text()))
        saved = json.loads((data / 'faces/2026/provenance.json').read_text())['leagues']['EPL']
        self.assertEqual(saved.pop('identityRegistry'), 'assets/face-rosters/identities/epl.json')
        self.assertEqual(report, saved)
        self.assertEqual((len(report['teams']), report['sourceRosterCount'], len(players)), (20, 618, 618))
        self.assertEqual(len({p['headshotUrl'] for p in players}), len(players))
        self.assertEqual(sum(p['id'].startswith('pl-') for p in players), 240)
        self.assertIn('Ben White', next(p['answers'] for p in players if p['id'] == '11'))
        self.assertTrue(next(p for p in players if p['id'] == '6')['isAllStar'])
        self.assertFalse(next(p for p in identities if p['id'] == '6')['isAllStar'])
        research['teams'][0]['playerProfiles']['Ben White'] = 'https://www.premierleague.com/en/players/0/ben-white/overview'
        with self.assertRaisesRegex(ValueError, 'Unregistered Premier League profile'):
            module.build_import(research, identities, teams)

    def test_epl_profile_and_photo_codes_must_match(self):
        registry = json.loads((ROOT / 'assets/face-rosters/identities/epl.json').read_text())
        registry['entries'][0]['player']['headshotUrl'] = registry['entries'][1]['player']['headshotUrl']
        with self.assertRaisesRegex(ValueError, 'provider identity disagree'):
            module.reviewed_identity_players(registry, 'EPL', set())

    def test_nhl_snapshot_reproduces_every_listed_player(self):
        research = json.loads((ROOT / 'assets/face-rosters/research/2026/nhl-roster-research.json').read_text())
        data = ROOT / 'src/main/resources/data'
        players, report = module.build_import(research, module.load_identities('NHL'),
            json.loads((data / 'logos/nhl.json').read_text()))
        self.assertEqual(players, json.loads((data / 'faces/2026/nhl.json').read_text()))
        saved = json.loads((data / 'faces/2026/provenance.json').read_text())['leagues']['NHL']
        self.assertEqual(saved.pop('identityRegistry'), 'assets/face-rosters/identities/nhl.json')
        self.assertEqual(report, saved)
        self.assertEqual((len(report['teams']), report['sourceRosterCount'], len(players)), (32, 816, 816))
        self.assertEqual(len({p['headshotUrl'] for p in players}), len(players))
        self.assertTrue(all(p['name'] in p['answers'] for p in players))
        self.assertTrue(all(not team['pendingDetails'] for team in report['teams']))

    def test_nhl_profile_id_must_match_the_registered_identity(self):
        registry = json.loads((ROOT / 'assets/face-rosters/identities/nhl.json').read_text())
        verification = registry['entries'][0]['verification']
        verification['profileUrl'] = verification['imageSourceUrl'] = 'https://www.eliteprospects.com/player/0/wrong'
        with self.assertRaisesRegex(ValueError, 'provider identity disagree'):
            module.reviewed_identity_players(registry, 'NHL', set())

    def test_nfl_active_rosters_reproduce_quiz_and_preserve_namesakes(self):
        research = json.loads((ROOT / 'assets/face-rosters/research/2026/nfl-roster-research.json').read_text())
        data = ROOT / 'src/main/resources/data'
        players, report = module.build_import(research, module.load_identities('NFL'),
            json.loads((data / 'logos/nfl.json').read_text()))
        self.assertEqual(players, json.loads((data / 'faces/2026/nfl.json').read_text()))
        saved = json.loads((data / 'faces/2026/provenance.json').read_text())['leagues']['NFL']
        self.assertEqual(saved.pop('identityRegistry'), 'assets/face-rosters/identities/nfl.json')
        self.assertEqual(report, saved)
        self.assertEqual((len(report['teams']), report['sourceRosterCount'], len(players)), (32, 1689, 1689))
        self.assertEqual(len({p['headshotUrl'] for p in players}), len(players))
        self.assertTrue(all(p['name'] in p['answers'] for p in players))
        self.assertEqual({p['id'] for p in players if p['name'] == 'Marcus Harris'}, {'4573152', '4570469'})
        self.assertEqual(len({p['id'] for p in players if p['name'] == 'Justin Jefferson'}), 2)

    def test_bundled_mlb_research_reproduces_data_without_duplicate_or_wrong_identities(self):
        research = json.loads((ROOT / 'assets/face-rosters/research/2026/mlb-roster-research.json').read_text())
        faces = ROOT / 'src/main/resources/data/faces'
        players, report = module.build_import(research, module.load_identities('MLB'),
            json.loads((ROOT / 'src/main/resources/data/logos/mlb.json').read_text()))
        self.assertEqual(players, json.loads((faces / '2026/mlb.json').read_text()))
        saved_report = json.loads((faces / '2026/provenance.json').read_text())['leagues']['MLB']
        self.assertEqual(saved_report.pop('identityRegistry'), 'assets/face-rosters/identities/mlb.json')
        self.assertEqual(report, saved_report)
        self.assertEqual((report['researchedTeamCount'], report['sourceRosterCount'], len(players)), (30, 780, 775))
        self.assertEqual(len(players), len({p['id'] for p in players}))
        self.assertEqual(len(players), len({p['headshotUrl'] for p in players}))
        self.assertTrue(all(p['name'] in p['answers'] for p in players))
        self.assertTrue(next(p for p in players if p['name'] == 'Drake Baldwin')['isAllStar'])
        self.assertFalse(next(p for p in module.load_identities('MLB') if p['name'] == 'Drake Baldwin')['isAllStar'])
        muncys = [p for p in players if p['name'] == 'Max Muncy']
        self.assertEqual({p['id'] for p in muncys}, {'33303', '4872686'})
        self.assertEqual(next(p for p in players if p['id'] == '38851')['team'], 'St. Louis Cardinals')
        self.assertEqual(next(p for p in players if p['id'] == '5265417')['team'], 'Los Angeles Angels')
        self.assertEqual(next(p for p in players if p['id'] == '42462')['team'], 'Chicago White Sox')
        self.assertEqual(next(p for p in players if p['id'] == '39949')['team'], 'New York Yankees')
        self.assertEqual(next(p for p in players if p['id'] == '40344')['team'], 'New York Mets')
        self.assertEqual(next(p for p in players if p['id'] == '33750')['team'], 'Milwaukee Brewers')
        self.assertEqual(next(p for p in players if p['id'] == '4722599')['team'], 'Miami Marlins')


if __name__ == '__main__':
    unittest.main()
