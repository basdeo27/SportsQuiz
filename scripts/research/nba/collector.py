from http.client import HTTPException
from ..common import ROOT

from . import espn, wikidata

ROSTER = ROOT / "src/main/resources/data/faces/2026/nba.json"


def collect(sources, player_id, name, season, *, game_year=None, season_loader=None):
    if not player_id.isascii() or not player_id.isdecimal() or not 1947 <= season <= 2100:
        raise ValueError("Use a numeric ESPN ID and a four-digit NBA season ending year")
    game_year = season if game_year is None else game_year
    if not 1947 <= game_year <= season:
        raise ValueError("Game year outside collection window")
    base = espn.BASE + player_id
    profile = sources.get("profile", base)
    player = espn.identity(profile, player_id, name)
    result = dict(schemaVersion=1, player=player, seasonEndYear=season, gameLogEndYear=game_year, sources=sources.records, issues=[])
    for key, fetch in (
        ("seasons", lambda: season_loader(sources, season) if season_loader else espn.seasons(
            sources.get("seasons", f"{base}/stats?season={season}"), season)),
        ("games", lambda: espn.games(sources.get("games", f"{base}/gamelog?season={game_year}"), game_year)),
        ("wikidata", lambda: wikidata.collect(sources, player_id, season)),
    ):
        try:
            result[key] = fetch()
        except (OSError, HTTPException, KeyError, TypeError, ValueError, StopIteration) as error:
            result["issues"].append(f"{key}: {type(error).__name__} {error}")
    if "seasons" in result:
        result["nbaTimeline"] = espn.timeline(result["seasons"])
        if any(not row["team"] and not row.get("aggregate") for row in result["seasons"]):
            result["issues"].append("Unresolved season team")
    if "games" in result and "seasons" in result:
        problems = espn.reconcile(result["seasons"], result["games"], game_year)
        result["regularSeasonCheck"] = "mismatch" if problems else "matched"
        result["issues"].extend(problems)
    if "wikidata" in result:
        data = result["wikidata"]
        nba_names = {espn.normalize(t["team"]) for t in result.get("nbaTimeline", [])}
        for label in data["labels"].values():
            label["matchesNbaTeamName"] = espn.normalize(label["name"] or "") in nba_names
        for key in ("memberships", "awards"):
            if not data[key]:
                result["issues"].append(f"No {key} statements")
        if not data["jerseyStatements"] and not any(t["numbers"] for t in data["memberships"]):
            result["issues"].append("No jersey number statements")
        if any(not label["name"] for label in data["labels"].values()):
            result["issues"].append("Some Wikidata labels unavailable")
    return result
