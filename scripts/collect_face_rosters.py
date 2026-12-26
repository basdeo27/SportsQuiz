#!/usr/bin/env python3
"""Collect season-specific ESPN rosters into a review directory, never the live pool.

python3 scripts/collect_face_rosters.py --year 2026 --league NBA
python3 scripts/collect_face_rosters.py --year 2026 --league ALL

Year is season START year. NBA/NHL provider seasons use END year. Explicitly
inspect the returned season metadata before promoting any draft into resources.
No API key or third-party Python dependencies required.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import time
import unicodedata
from urllib.parse import urlencode
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
FACES = ROOT / 'src/main/resources/data/faces'
SPORTS = {'NBA': 'basketball/nba', 'NHL': 'hockey/nhl', 'MLB': 'baseball/mlb',
          'NFL': 'football/nfl', 'EPL': 'soccer/eng.1'}


def fetch(url):
    request = Request(url, headers={'User-Agent': 'SportsQuizRosterResearch/1.0', 'Accept': 'application/json'})
    for attempt in range(3):
        try:
            with urlopen(request, timeout=30) as response:
                return json.load(response)
        except Exception:
            if attempt == 2:
                raise
            time.sleep(attempt + 1)


def slug(value):
    value = unicodedata.normalize('NFKD', value).encode('ascii', 'ignore').decode().lower()
    return re.sub(r'[^a-z0-9]+', '-', value).strip('-')


def athletes(payload):
    """ESPN basketball/soccer are flat; football/baseball/hockey can group by position."""
    result = []
    for entry in payload.get('athletes', []):
        result.extend(entry['items'] if isinstance(entry.get('items'), list) else [entry])
    return result


def normalize_roster(payload, league, team, previous):
    result = []
    seen = set()
    for athlete in athletes(payload):
        identity = str(athlete.get('id', '')).strip()
        name = athlete.get('displayName', '').strip()
        image = athlete.get('headshot', {}).get('href', '')
        if not identity or not name or not image.startswith('https://'):
            raise ValueError(f'{team["displayName"]}: player identity/name/HTTPS headshot missing; review raw response')
        if identity in seen:
            raise ValueError(f'Duplicate player {identity} on {team["displayName"]}')
        seen.add(identity)
        # Legacy EPL numeric IDs are from a different provider, not ESPN identities.
        old = previous.get(identity, {}) if league != 'EPL' else {}
        result.append({'id': identity, 'name': name, 'team': team['displayName'],
                       'teamId': team['quizTeamId'], 'headshotUrl': image,
                       'answers': list(dict.fromkeys(old.get('answers', []) + [name, athlete.get('lastName') or name])),
                       # Retain curated difficulty eligibility. Do not imply a new season award.
                       'isAllStar': old.get('isAllStar', False)})
    if not result:
        raise ValueError(f'Empty roster: {team["displayName"]}')
    return result


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + '.tmp')
    temporary.write_text(json.dumps(value, indent=2, ensure_ascii=False) + '\n')
    temporary.replace(path)


def collect(league, year, output):
    provider_season = year + 1 if league in ('NBA', 'NHL') else year
    base = f'https://site.api.espn.com/apis/site/v2/sports/{SPORTS[league]}'
    teams_url = f'{base}/teams?{urlencode(dict(season=provider_season, limit=1000))}'
    target = output / str(year) / league.lower()
    if (target / 'players.draft.json').exists():
        raise FileExistsError(f'{target}: draft already exists; choose a fresh --output directory')
    payload = fetch(teams_url)
    write_json(target / 'raw/teams.json', payload)
    teams = [entry['team'] for sport in payload.get('sports', [])
             for competition in sport.get('leagues', []) for entry in competition.get('teams', [])]
    if not teams:
        raise ValueError(f'{league}: no teams returned')
    # Reject pagination rather than silently publishing only a page of teams.
    if payload.get('count', len(teams)) > len(teams):
        raise ValueError(f'{league}: paginated team response; inspect raw teams before proceeding')
    old = {p['id']: p for p in json.loads((FACES / f'{league.lower()}.json').read_text())}
    logos = json.loads((ROOT / f'src/main/resources/data/logos/{league.lower()}.json').read_text())
    team_ids = {slug(t['name']): t['id'] for t in logos}
    collected, sources = [], []
    for index, team in enumerate(teams, 1):
        identity = str(team['id'])
        if not re.fullmatch(r'\d+', identity):
            raise ValueError('Unexpected provider team ID')
        team['quizTeamId'] = team_ids.get(slug(team['displayName']), f'{league.lower()}-{slug(team["displayName"])}')
        url = f'{base}/teams/{identity}/roster?season={provider_season}'
        roster = fetch(url)
        write_json(target / f'raw/team-{identity}.json', roster)
        returned_season = roster.get('season', {})
        reported_year = returned_season.get('year') if isinstance(returned_season, dict) else returned_season
        if reported_year is not None and int(reported_year) != provider_season:
            raise ValueError(f'{league} {team["displayName"]}: requested season {provider_season}, got {reported_year}; refusing stale data')
        players = normalize_roster(roster, league, team, old)
        collected.extend(players)
        sources.append({'team': team['displayName'], 'teamId': team['quizTeamId'], 'url': url,
                        'reportedSeason': returned_season, 'seasonConfirmed': reported_year is not None,
                        'playerCount': len(players)})
        print(f'{league} {index}/{len(teams)}: {team["displayName"]}: {len(players)} players', flush=True)
        time.sleep(0.2)
    identities = [p['id'] for p in collected]
    if len(set(identities)) != len(identities):
        raise ValueError(f'{league}: a player appears on multiple teams; resolve membership before importing')
    write_json(target / 'players.draft.json', collected)
    write_json(target / 'provenance.json', {'year': year, 'providerSeason': provider_season,
               'collectedAt': datetime.now(timezone.utc).isoformat(), 'status': 'needs-review',
               'league': league, 'teamsSource': teams_url, 'teams': sources,
               'notes': 'Not published. Verify season semantics and roster completeness, reconcile team IDs, inspect images, review difficulty eligibility. Missing season metadata is not confirmation. Live CDN images are not historical snapshots.'})
    return len(collected)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--year', type=int, required=True)
    parser.add_argument('--league', choices=[*SPORTS, 'ALL'], default='ALL')
    parser.add_argument('--output', type=Path, default=ROOT / 'assets/face-rosters/research')
    args = parser.parse_args()
    if not 1900 <= args.year <= 2100:
        parser.error('--year must be between 1900 and 2100')
    failures = []
    for league in SPORTS if args.league == 'ALL' else [args.league]:
        try:
            count = collect(league, args.year, args.output)
            print(f'{league}: saved {count} draft players for review')
        except Exception as error:
            failures.append(league)
            print(f'{league}: FAILED: {error}', flush=True)
    return 1 if failures else 0


if __name__ == '__main__':
    raise SystemExit(main())
