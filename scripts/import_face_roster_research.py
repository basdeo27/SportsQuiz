#!/usr/bin/env python3
"""Import sourced season rosters using already-reviewed player identities.

The input records team membership separately from identity/headshot records.
Missing or ambiguous identities stay in provenance; no headshot URLs are guessed.
By default this prints a report. --write updates the selected league's playable
year file and its provenance, without changing the default year or other leagues.
"""
import argparse
from copy import deepcopy
from datetime import date
import json
from pathlib import Path
import re
import unicodedata
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[1]
FACES = ROOT / 'src/main/resources/data/faces'


def normalized_name(value):
    return ''.join(c for c in unicodedata.normalize('NFKD', value) if c.isalnum()).casefold()


EPL_PHOTO = re.compile(
    r'^https://resources\.premierleague\.com/premierleague(?:25)?/photos/players/110x140/p?(\d+)\.png$'
)


def premier_league_code(profile):
    match = re.fullmatch(r'https://www\.premierleague\.com/en/players/(\d+)/[^/]+/overview', profile)
    if not match:
        raise ValueError('Invalid Premier League player profile')
    return match[1]


def reviewed_identity_players(registry, league, existing_ids):
    """Validate source-linked identity additions; never replace archive identities."""
    if registry['league'] != league:
        raise ValueError('Identity registry league does not match research')
    reviewed_on = date.fromisoformat(registry['reviewedOn'])
    players = []
    seen = set(existing_ids)
    patterns = {
        'ESPN': (r'headshots/mlb/players/full/(\d+)', ''),
        'FOX': (r'application/mlb/headshots/(\d+)', 'fox-mlb-'),
        'MLBAM': (r'people/(\d+)/headshot/', 'mlbam-'),
        'FANTASYPROS': (r'players/mlb/(\d+)/headshot/', 'fantasypros-mlb-')
    }
    if league == 'EPL':
        patterns = {'PremierLeague': (EPL_PHOTO, 'pl-')}
    if league == 'NBA':
        patterns = {'NBA': (r'^https://cdn\.nba\.com/headshots/nba/latest/\d+x\d+/(\d+)\.png$', 'nba-')}
    if league == 'NHL':
        patterns = {'EliteProspects': (r'^https://www\.eliteprospects\.com/player/(\d+)/', 'ep-')}
    if league == 'NFL':
        patterns = {
            'NFL': (r'^https://static\.www\.nfl\.com/image/(?:upload|private)/[^ ]+/league/([a-z0-9]+)$', 'nfl-'),
            'NFLClub': (r'^https://static\.clubs\.nfl\.com/image/upload/.+/([a-z0-9]+)\.jpg$', 'nfl-club-'),
            'FOX': (r'^https://b\.fssta\.com/uploads/application/nfl/headshots/(\d+)\.', 'fox-nfl-'),
            'Arizona': (r'^https://d11rxijfksshz7\.cloudfront\.net/images/.+/(\w+)\.jpg', 'arizona-'),
        }
    for entry in registry['entries']:
        player, verification = entry['player'], entry['verification']
        if set(player) != {'id', 'name', 'headshotUrl', 'answers', 'isAllStar'}:
            raise ValueError('Identity player fields must match the face quiz schema')
        if not player['id'] or player['id'] in seen:
            raise ValueError(f'Identity addition would overwrite or duplicate an ID: {player["id"]}')
        seen.add(player['id'])
        if (not player['name'].strip() or not player['answers']
                or any(not isinstance(a, str) or not a.strip() for a in player['answers'])
                or not isinstance(player['isAllStar'], bool)):
            raise ValueError('Identity addition needs a name, answers and explicit difficulty eligibility')
        if league == 'EPL':
            # The CDN uses the profile code. This does not establish that the file is live.
            matched = (verification['method'] == 'premier-league-profile-code'
                       and premier_league_code(verification['profileUrl']) == verification['providerId'])
        else:
            matched = (verification['method'] == 'indexed-profile-portrait'
                       and verification['observedImageUrl'] == player['headshotUrl'])
        if not matched or normalized_name(verification['sourcePlayerName']) != normalized_name(player['name']):
            raise ValueError(f'Unmatched identity/headshot source evidence: {player["name"]}')
        urls = [player['headshotUrl'], verification['profileUrl'], verification['imageSourceUrl']]
        if player['isAllStar']:
            urls.append(verification.get('eligibilitySourceUrl', ''))
        if any(not url.startswith('https://') for url in urls):
            raise ValueError('Identity and eligibility evidence must use HTTPS sources')
        checked_on = date.fromisoformat(verification['checkedOn'])
        if checked_on > reviewed_on:
            raise ValueError('Identity check is dated after registry review')
        if verification['provider'] not in patterns:
            raise ValueError('Unsupported identity image provider')
        pattern, prefix = patterns[verification['provider']]
        identity_url = player['headshotUrl']
        if league == 'NHL':
            # Elite Prospects portraits use opaque filenames. The ID belongs to the profile.
            identity_url = verification['profileUrl']
            if (verification['imageSourceUrl'] != identity_url or not player['headshotUrl'].startswith((
                    'https://files.eliteprospects.com/layout/players/',
                    'https://dmo80yt5fpxz.cloudfront.net/players/medium/'))):
                raise ValueError('NHL portrait needs a matching profile and player image source')
        token = re.search(pattern, unquote(identity_url))
        if (not token or token[1] != verification['providerId']
                or player['id'] != prefix + verification['providerId']):
            raise ValueError(f'Image and provider identity disagree: {player["name"]}')
        if league == 'NBA':
            profile = re.fullmatch(r'https://www\.nba\.com/player/(\d+)/[\w-]+/?', verification['profileUrl'])
            if (not profile or profile[1] != token[1]
                    or verification['imageSourceUrl'] != verification['profileUrl']):
                raise ValueError('NBA profile and portrait must share a player ID and source')
        if verification['provider'] == 'MLBAM' and re.match(r'https://www\.m(?:i)?lb\.com/(?:es/)?player/', verification['profileUrl']):
            if not re.search(r'[-/]' + verification['providerId'] + r'/?$', verification['profileUrl']):
                raise ValueError('MLB profile and portrait belong to different IDs')
        if verification['provider'] == 'ESPN':
            profile_id = re.search(r'/id/(\d+)', verification['profileUrl'])
            if profile_id:
                if profile_id[1] != verification['providerId']:
                    raise ValueError('ESPN profile and portrait belong to different IDs')
            elif verification['providerId'] not in verification.get('identitySourceUrl', ''):
                raise ValueError('Roster images require independent player-ID evidence')
        players.append(deepcopy(player))
    return players


def load_identities(league, faces=FACES, root=ROOT):
    identities = json.loads((faces / f'{league.lower()}.json').read_text())
    registry_path = root / f'assets/face-rosters/identities/{league.lower()}.json'
    if registry_path.exists():
        registry = json.loads(registry_path.read_text())
        identities.extend(reviewed_identity_players(registry, league, {p['id'] for p in identities}))
    return identities


def build_import(research, identities, teams):
    """Return playable entries and an auditable per-team coverage report."""
    year = research['year']
    if not isinstance(year, int) or not 2026 <= year <= 2100:
        raise ValueError('Research imports require a versioned year >= 2026; the original archive is immutable')
    date.fromisoformat(research['researchedOn'])
    team_ids = {team['name']: team['id'] for team in teams}
    known_team_ids = set(team_ids.values())
    identity_by_id = {}
    by_name = {}
    for identity in identities:
        identity_id = identity['id']
        if identity_id in identity_by_id:
            raise ValueError(f'Duplicate identity record: {identity_id}')
        identity_by_id[identity_id] = identity
        for name in [identity['name'], *identity.get('answers', [])]:
            by_name.setdefault(normalized_name(name), {})[identity_id] = identity
    by_profile_code = {}
    if research['league'] == 'EPL':
        for identity in identities:
            token = EPL_PHOTO.fullmatch(identity['headshotUrl'])
            if not token or token[1] in by_profile_code:
                raise ValueError('Missing or duplicate Premier League portrait code')
            by_profile_code[token[1]] = identity
    overrides = research.get('identityOverrides', {})
    eligibility = research.get('allStarAdditions', {})
    additions = eligibility.get('playersById', {})
    if additions and not eligibility.get('source', '').startswith('https://'):
        raise ValueError('All-Star additions require a source')
    used_overrides = set()
    players, coverage = [], []
    imported_ids, researched_teams, researched_names = set(), set(), set()
    researched_team_ids = set()
    for roster in research['teams']:
        team = roster['team']
        team_id = roster.get('teamId', team_ids.get(team))
        if team_id not in known_team_ids or team in researched_teams or team_id in researched_team_ids:
            raise ValueError(f'Unknown or duplicate researched team: {team}')
        if team in team_ids and team_ids[team] != team_id:
            raise ValueError(f'Team name and ID disagree: {team}')
        researched_teams.add(team)
        researched_team_ids.add(team_id)
        if not roster['source'].startswith('https://'):
            raise ValueError(f'Missing HTTPS source: {team}')
        date_key = 'sourceRosterUpdated' if 'sourceRosterUpdated' in roster else 'sourceRosterDate'
        roster_date = date.fromisoformat(roster[date_key])
        if roster_date > date.fromisoformat(research['researchedOn']):
            raise ValueError(f'Roster source is dated after research: {team}')
        if not roster['players']:
            raise ValueError(f'Empty source roster: {team}')
        profiles = roster.get('playerProfiles', {})
        if by_profile_code and set(profiles) != set(roster['players']):
            raise ValueError(f'Premier League profile list does not match roster: {team}')
        pending = []
        imported = []
        holds = roster.get('withheldPlayers', {})
        if set(holds) - set(roster['players']):
            raise ValueError(f'Withheld player is not on source roster: {team}')
        for name in roster['players']:
            normalized = normalized_name(name)
            source_key = (team, normalized)
            if not normalized or source_key in researched_names:
                raise ValueError(f'Empty or duplicate researched player: {name}')
            researched_names.add(source_key)
            if name in holds:
                hold = holds[name]
                if not hold.get('reason') or not hold.get('source', '').startswith('https://'):
                    raise ValueError(f'Withheld player requires reason and source: {name}')
                pending.append({'name': name, **hold})
                continue
            candidates = by_name.get(normalized, {})
            override_key = f'{team}::{name}' if f'{team}::{name}' in overrides else name
            if by_profile_code:
                # Display names and surnames are not unique across squads.
                identity = by_profile_code.get(premier_league_code(profiles[name]))
                if not identity:
                    raise ValueError(f'Unregistered Premier League profile: {name}')
            elif override_key in overrides:
                override = overrides[override_key]
                identity = identity_by_id.get(override['id'])
                if not identity or identity['name'] != override['expectedName'] or not override.get('reason'):
                    raise ValueError(f'Invalid identity override: {name}')
                used_overrides.add(override_key)
            elif len(candidates) == 1:
                identity = next(iter(candidates.values()))
            else:
                pending.append({'name': name, 'reason': 'ambiguous identity' if candidates else 'identity/headshot not yet verified'})
                continue
            if identity['id'] in imported_ids:
                raise ValueError(f'Player assigned to more than one team: {name} ({identity["id"]})')
            if not identity['headshotUrl'].startswith('https://'):
                raise ValueError(f'Identity has no HTTPS headshot: {name}')
            imported_ids.add(identity['id'])
            player = deepcopy(identity)
            if player['id'] in additions:
                if additions[player['id']] != player['name']:
                    raise ValueError('All-Star name and ID disagree')
                player['isAllStar'] = True
            player.update(team=team, teamId=team_id)
            player['answers'] = list(dict.fromkeys([*player.get('answers', []), player['name'], name]))
            players.append(player)
            imported.append({'sourceName': name, 'id': identity['id'], 'name': identity['name']})
        coverage.append({
            'team': team, 'teamId': team_id, 'source': roster['source'],
            date_key: roster[date_key],
            **({key: roster[key] for key in ('sourceRosterDateBasis', 'rosterScope') if key in roster}),
            'viewedOn': roster.get('viewedOn', research['researchedOn']),
            'sourceRosterCount': len(roster['players']), 'importedCount': len(imported),
            'importedPlayers': imported,
            'pendingIdentityAndHeadshot': [p['name'] for p in pending],
            'pendingDetails': pending,
            **({'notes': roster['notes']} if roster.get('notes') else {})
        })
    if set(overrides) != used_overrides:
        raise ValueError('Unused identity override; research names may have changed')
    if set(additions) - imported_ids:
        raise ValueError('All-Star additions must reference imported players')
    players.sort(key=lambda player: (player['team'], player['name']))
    result = {'season': research['season'], 'researchedOn': research['researchedOn'],
              'scope': research['scope'], 'researchedTeamCount': len(coverage),
              'expectedTeamCount': len(teams), 'importedCount': len(players),
              'sourceRosterCount': sum(t['sourceRosterCount'] for t in coverage),
              'identityOverrides': overrides, 'teams': coverage}
    if additions:
        result['allStarAdditions'] = eligibility
    return players, result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('research', type=Path)
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    research = json.loads(args.research.read_text())
    league = research['league']
    if league not in {'NBA', 'NHL', 'MLB', 'NFL', 'EPL'}:
        parser.error('Unknown league')
    identities = load_identities(league)
    teams = json.loads((ROOT / f'src/main/resources/data/logos/{league.lower()}.json').read_text())
    players, coverage = build_import(research, identities, teams)
    registry_path = ROOT / f'assets/face-rosters/identities/{league.lower()}.json'
    if registry_path.exists():
        coverage['identityRegistry'] = str(registry_path.relative_to(ROOT))
    print(f'{league}: {len(players)}/{coverage["sourceRosterCount"]} players across '
          f'{coverage["researchedTeamCount"]}/{coverage["expectedTeamCount"]} teams; '
          f'{coverage["sourceRosterCount"] - len(players)} players pending verification or withheld')
    if args.write:
        destination = FACES / str(research['year'])
        # Finish validation/serialization before changing either file.
        provenance_path = destination / 'provenance.json'
        provenance = json.loads(provenance_path.read_text()) if provenance_path.exists() else {'status': 'partial', 'leagues': {}}
        provenance['leagues'][league] = coverage
        provenance['updatedOn'] = research['researchedOn']
        provenance['status'] = 'partial'
        documents = [(destination / f'{league.lower()}.json', players), (provenance_path, provenance)]
        serialized = [(path, json.dumps(value, ensure_ascii=False, indent=2) + '\n') for path, value in documents]
        destination.mkdir(parents=True, exist_ok=True)
        for path, content in serialized:
            temporary = path.with_suffix(path.suffix + '.tmp')
            temporary.write_text(content)
            temporary.replace(path)
        print(f'Updated {destination}; review seasons.json coverage notes separately.')


if __name__ == '__main__':
    main()
