"""ESPN statistics use the season's ending year. Never infer games from current roster membership."""
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
import re
from zoneinfo import ZoneInfo

from ..common import normalize, timeline

BASE = "https://site.web.api.espn.com/apis/common/v3/sports/basketball/nba/athletes/"


def identity(profile, player_id, expected_name):
    athlete = profile["athlete"]
    if (str(athlete["id"]) != player_id or not normalize(expected_name)
            or normalize(athlete["displayName"]) != normalize(expected_name)):
        raise ValueError("ESPN identity mismatch. Check the player ID and expected name.")
    return {"espnId": player_id, "name": athlete["displayName"], "source": "profile",
            "profileClaims": {"position": (athlete.get("position") or {}).get("displayName"),
                              "draft": athlete.get("displayDraft"), "debutYear": athlete.get("debutYear"),
                              "dobAsDisplayed": athlete.get("displayDOB"), "status": "unverified_claims"}}


def metrics(labels, values, fields, integral=False):
    if len(labels) != len(set(labels)) or len(labels) != len(values):
        raise ValueError("Misaligned statistics columns")
    cells = dict(zip(labels, values))
    result = {}
    for field in fields:
        raw = str(cells[field])
        if not re.fullmatch(r"\d+(?:\.\d+)?", raw):
            raise ValueError(f"Invalid {field} value")
        if integral or field == "GP":
            if not raw.isdigit():
                raise ValueError(f"Noninteger {field}")
            result[field] = int(raw)
        else:
            result[field] = float(raw)
    return result


def seasons(data, through):
    groups = [c for c in data["categories"] if c["name"] == "averages"
              and c["displayName"] == "Regular Season Averages"]
    if len(groups) != 1:
        raise ValueError("Missing regular season averages")
    group = groups[0]
    extra_by_team = {}
    for category in data["categories"]:
        key = {"totals": "3PT", "miscellaneous": "TD3"}.get(category["name"])
        if not key or key not in category["labels"]:
            continue
        for item in category["statistics"]:
            cells = dict(zip(category["labels"], item["stats"], strict=True))
            extra_by_team.setdefault((item["season"]["year"], item.get("teamSlug")), {})[key] = cells[key]
    rows = []
    for row in group["statistics"]:
        year = int(row["season"]["year"])
        if year > through:
            continue
        team = data["teams"].get(row.get("teamSlug"), {})
        if team and str(team["id"]) != str(row["teamId"]):
            raise ValueError("Season team ID mismatch")
        stats = metrics(group["labels"], row["stats"], ("GP", "PTS", "REB", "AST", "FG%"))
        aggregate = not team and row.get("teamSlug", "").endswith(" Totals")
        extras = {k: v for k, v in zip(group["labels"], row["stats"]) if k in ("STL", "BLK", "3P%", "FT%")}
        extras.update(extra_by_team.get((year, row.get("teamSlug")), {}))
        rows.append(dict(endYear=year, aggregate=aggregate, extraStats=extras, season=row["season"]["displayName"], teamId=row.get("teamId"),
                         team=team.get("displayName"), perGame={k: stats[k] for k in ("PTS", "REB", "AST")},
                         games=stats["GP"], fieldGoalPct=stats["FG%"], source="seasons"))
    return sorted(rows, key=lambda r: r["endYear"])


def phase(label, note):
    if re.search(r"all[- ]star game", note, re.I):
        return "all_star"
    if re.search(r"(?:in-season tournament|nba cup).*?(?:championship|\bfinal\b)", note, re.I):
        return "cup_final"
    if "play in" in label.lower().replace("-", " "):
        return "play_in"
    return {"Regular Season": "regular", "Postseason": "playoffs", "Preseason": "preseason"}.get(label, "other")


def games(data, year):
    selected = next((f for f in data["filters"] if f["name"] == "season"), None)
    if not selected:
        raise ValueError("No ESPN season filter or game log")
    if str(selected["value"]) != str(year):
        raise ValueError("ESPN returned a different game log season")
    rows = {}
    for section in data["seasonTypes"]:
        label = section["displayName"]
        if not label.startswith(f"{year-1}-{year%100:02d} "):
            raise ValueError("Unexpected game log season label")
        for group in section["categories"]:
            for entry in group.get("events", []):
                key = str(entry["eventId"])
                event = data["events"][key]
                if str(event["id"]) != key:
                    raise ValueError("Mismatched game ID")
                note = event.get("eventNote") or ""
                stage = phase(label.split(" ", 1)[1], note)
                if stage == "preseason":
                    continue
                stamp = datetime.fromisoformat(event["gameDate"].replace("Z", "+00:00"))
                if stamp.tzinfo is None:
                    raise ValueError("Missing game time zone")
                home, away = str(event["homeTeamId"]), str(event["awayTeamId"])
                team, opponent = event["team"], event["opponent"]
                if {str(team["id"]), str(opponent["id"])} != {home, away} or home == away:
                    raise ValueError("Inconsistent game teams")
                home_score, away_score = int(event["homeTeamScore"]), int(event["awayTeamScore"])
                own, other = (home_score, away_score) if str(team["id"]) == home else (away_score, home_score)
                row = dict(eventId=key, dateET=stamp.astimezone(ZoneInfo("America/New_York")).date().isoformat(),
                           phase=stage, team=team["abbreviation"], opponent=opponent["displayName"],
                           teamScore=own, opponentScore=other, note=note, source="games",
                           stats=metrics(data["labels"], entry["stats"], ("PTS", "REB", "AST"), integral=True))
                row["extraStats"] = {k: v for k, v in zip(data["labels"], entry["stats"])
                                     if k in ("STL", "BLK", "MIN", "FG", "FT", "3PT")}
                if key in rows and rows[key] != row:
                    raise ValueError("Conflicting duplicate game")
                rows[key] = row
    return sorted(rows.values(), key=lambda r: (r["dateET"], r["eventId"]))


def reconcile(season_rows, game_rows, year):
    rows = [s for s in season_rows if s["endYear"] == year]
    rows = [s for s in rows if s.get("aggregate")] or rows
    regular = [g for g in game_rows if g["phase"] == "regular"]
    if len(rows) != 1 or not regular:
        return ["No unique season line or no regular games to compare"]
    issues = []
    if rows[0]["games"] != len(regular):
        issues.append(f"Regular games differ: season {rows[0]['games']}, log {len(regular)}")
    for field, expected in rows[0]["perGame"].items():
        mean = Decimal(sum(g["stats"][field] for g in regular)) / len(regular)
        if mean.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP) != Decimal(str(expected)):
            issues.append(f"{field} per game differs from season average")
    return issues


def identity_profile(sources, player_id):
    athlete = sources.get("profile", BASE + player_id)["athlete"]
    return athlete["id"], athlete["displayName"], (athlete.get("fullName"), athlete.get("shortName"))
