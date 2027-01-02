"""Resolve NHL identities and cache official league records for the June 2024 pilot."""
import re
from datetime import date

from ..common import ROOT, normalize

BASE = ROOT / ".research/nhl"
REFERENCE = ROOT / "src/main/resources/research/nhl-athlete-hint-ideas-first-20.md"
API = "https://api-web.nhle.com/v1/player/"
CUTOFF = 2024
MONTHS = "January February March April May June July August September October November December".split()


def players():
    sections = re.split(r"^## \d+\. (.+?) — `(nhl_\d+)`", REFERENCE.read_text(), flags=re.M)
    for name, key, section in zip(sections[1::3], sections[2::3], sections[3::3], strict=True):
        yield key, name, section


def search(cache, name):
    query = normalize(name.split()[-1])
    url = "https://search.d3.nhle.com/api/v1/search/player?culture=en-us&limit=50&q=" + query
    hits = cache.get("search", url, array=True)
    allowed = {normalize(name)}
    if name == "Alexander Ovechkin":
        allowed.add("alexovechkin")
    matches = [r for r in hits if normalize(r["name"]) in allowed]
    if len(matches) != 1:
        raise ValueError(f"{name}: expected one result, got {len(matches)}")
    return matches[0]


def reference(section):
    season, game = [re.search(rf"^### {number}\. .*?\n\n\*\*\[Hint: _\]\*\* \*\*(.+?)\*\*",
                              section, re.M).group(1) for number in (4, 5)]
    day, month, year = game.split()[:3]
    played = date(int(year.rstrip(",")), MONTHS.index(month)+1, int(day))
    return int(season[:4]) + 1, season, played, game


def log(cache, pid, played, stage):
    end = played.year + (played.month >= 9)
    return cache.get("games", f"{API}{pid}/game-log/{end-1}{end}/{stage}")


def box(cache, event):
    return cache.get("box", f"https://api-web.nhle.com/v1/gamecenter/{event}/boxscore")


def profile(cache, name):
    result = search(cache, name)
    pid = result["playerId"]
    if not re.fullmatch(r"\d{7}", pid):
        raise ValueError("Bad NHL identity")
    data = cache.get("seasons", f"{API}{pid}/landing")
    actual = data["firstName"]["default"] + " " + data["lastName"]["default"]
    if str(data["playerId"]) != pid or normalize(actual) != normalize(result["name"]):
        raise ValueError(f"Profile mismatch for {name}")
    return data


def game_record(cache, pid, played, stage, international):
    archive = log(cache, pid, played, stage)
    end = played.year + (played.month >= 9)
    if archive["seasonId"] != (end-1)*10000+end or archive["gameTypeId"] != stage or end > CUTOFF:
        raise ValueError("Wrong game log")
    games = archive["gameLog"]
    if international:
        game = max(games, key=lambda x: (x["points"], x["goals"], x["gameDate"]))
    else:
        game, = [g for g in games if g["gameDate"] == played.isoformat()]
    return verified_game(cache, pid, archive, game)


def verified_game(cache, pid, archive, game):
    stage = archive["gameTypeId"]
    games = archive["gameLog"]
    score = box(cache, game["gameId"])
    if (score["id"], score["gameDate"], score["gameType"], score["season"]) != (
            game["gameId"], game["gameDate"], stage, archive["seasonId"]):
        raise ValueError("Box score mismatch")
    side, other = ("homeTeam", "awayTeam") if game["homeRoadFlag"] == "H" else ("awayTeam", "homeTeam")
    if (score[side]["abbrev"], score[other]["abbrev"]) != (game["teamAbbrev"], game["opponentAbbrev"]):
        raise ValueError("Opponent mismatch")
    row, = [r for group in score["playerByGameStats"][side].values() for r in group if r["playerId"] == pid]
    fields = ("shotsAgainst", "goalsAgainst") if row["position"] == "G" else ("goals", "assists", "points")
    if any(row[k] != game[k] for k in fields):
        raise ValueError("Individual line mismatch")
    return dict(date=game["gameDate"], team=game["teamAbbrev"], opponent=game["opponentAbbrev"],
                teamScore=score[side]["score"], opponentScore=score[other]["score"],
                stage=stage, eventId=score["id"], player=row, sampleSize=len(games))


def identity_profile(sources, player_id):
    data = sources.get("seasons", f"{API}{player_id}/landing")
    first, last = data["firstName"], data["lastName"]
    if not normalize(first["default"]) or not normalize(last["default"]):
        raise KeyError("Incomplete NHL name")
    canonical = first["default"] + " " + last["default"]
    aliases = [first[key] + " " + last[key] for key in sorted(first.keys() & last.keys())
               if key != "default" and first[key] and last[key]]
    if str(data["playerId"]) == "8471214" and normalize(canonical) == "alexovechkin":
        aliases.append("Alexander Ovechkin")
    return data["playerId"], canonical, aliases


def select_game(cache, pid, years, goalie, cutoff):
    """Try the busiest seasons first, ranking individual performances across stages."""
    for end in years:
        season = (end - 1) * 10000 + end
        candidates = []
        for stage in (2, 3):
            key = f"games-{season}-{stage}"
            try:
                archive = cache.get(key, f"{API}{pid}/game-log/{season}/{stage}")
                if archive["seasonId"] != season or archive["gameTypeId"] != stage:
                    continue
                games = archive["gameLog"]
            except (OSError, KeyError, TypeError, ValueError):
                continue
            for game in games or []:
                try:
                    played = date.fromisoformat(game["gameDate"])
                    if played.year + (played.month >= 9) != end or game["homeRoadFlag"] not in ("H", "R"):
                        continue
                    if type(game["gameId"]) is not int:
                        continue
                    value = game["shotsAgainst"] - game["goalsAgainst"] if goalie else game["points"]
                    if type(value) is not int or value < 0 or (played.year == cutoff and played.month > 6):
                        continue
                    candidates.append((value, played, game["gameId"], key, archive, game))
                except (KeyError, TypeError, ValueError):
                    continue
        for _, _, _, key, archive, game in sorted(candidates, key=lambda c: c[:3], reverse=True):
            try:
                record = verified_game(cache, pid, archive, game)
                if not record["team"] or not record["opponent"] or record["team"] == record["opponent"]:
                    continue
                if (record["player"]["position"] == "G") != goalie:
                    continue
                if any(type(record[k]) is not int or record[k] < 0 for k in ("teamScore", "opponentScore")):
                    continue
                yield record, key
            except (OSError, KeyError, TypeError, ValueError):
                continue
