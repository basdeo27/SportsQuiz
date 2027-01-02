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
