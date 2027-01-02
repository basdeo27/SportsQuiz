"""Build the first twenty NBA evidence files separately from the live quiz."""
import argparse
import csv
from datetime import date
from decimal import Decimal
from http.client import HTTPException
import io
import json
from pathlib import Path
import re

from . import espn
from .collector import ROOT, collect
from ..sources import Sources, encode, write

REFERENCE = ROOT / "src/main/resources/research/athlete-hint-ideas-first-20.md"
IDS = dict(zip((f"nba_{i:03}" for i in range(1, 21)), (
    "1966", "1035", "110", "3975", "614", "3202", "366", "215", "2334", "2335",
    "3032977", "3945274", "3112335", "6450", "3992", "3468", "1987", "609", "261", "1975"
), strict=True))
SEASON_CSV = ("https://raw.githubusercontent.com/sumitrodatta/bball-reference-datasets/"
              "2193619c0ebb671b8a3ce495edfbeaa666726e5c/Data/Player%20Per%20Game.csv")
MONTHS = "January February March April May June July August September October November December".split()


def bird_seasons(sources, through):
    # ESPN returns 404 for this retired player's career stats.
    rows = []
    data = sources.get("seasons", SEASON_CSV, csv=True)
    for row in csv.DictReader(io.StringIO(data)):
        if row["player_id"] != "birdla01" or row["lg"] != "NBA" or int(row["season"]) > through:
            continue
        if row["player"] != "Larry Bird" or row["team"] != "BOS":
            raise ValueError("Unexpected identity in historical season archive")
        year = int(row["season"])
        rows.append(dict(endYear=year, season=f"{year-1}-{year%100:02}", team="Boston Celtics",
                         teamId=None, aggregate=False, games=int(row["g"]), source="seasons",
                         perGame={k: float(row[f+"_per_game"]) for k, f in
                                  (("PTS", "pts"), ("REB", "trb"), ("AST", "ast"))},
                         fieldGoalPct=float(Decimal(row["fg_percent"]) * 100)))
    if not rows:
        raise ValueError("No verified Larry Bird season records")
    return sorted(rows, key=lambda r: r["endYear"])


def targets(text):
    players = {}
    for block in re.split(r"(?m)^## (?=\d+\. )", text)[1:]:
        name, key = re.match(r"\d+\. (.+?) — `(nba_\d+)`", block).groups()
        if key in players:
            raise ValueError("Duplicate benchmark ID")
        lines = [re.split(rf"(?m)^### {n}\. [^\n]+\n+", block)[1].splitlines()[0] for n in (4, 5)]
        season = int(re.search(r"(\d{4})[–-]\d{2}", lines[0])[1]) + 1
        day, month, year = re.search(r"(\d{1,2}) ([A-Za-z]+) (\d{4})", lines[1]).groups()
        when = date(int(year), MONTHS.index(month)+1, int(day))
        players[key] = (name, season, when, lines)
    if players.keys() != IDS.keys():
        raise ValueError("Expected the 20 NBA benchmark IDs")
    return players


def compare(line, row):
    if row is None:
        return {"status": "missing"}
    actual = {**row.get("perGame", row.get("stats", {})), **row.get("extraStats", {})}
    if "fieldGoalPct" in row:
        actual["FG%"] = row["fieldGoalPct"]
    expected = {k: v for v, k in re.findall(r"(\d+(?:\.\d+)?) (PTS|REB|AST|BLK|STL|MIN)\b", line)}
    if m := re.search(r"([\d.]+)% FG", line):
        expected["FG%"] = m[1]
    if m := re.search(r"(\d+) made threes", line):
        expected["3PM"] = m[1]
        actual["3PM"] = str(actual.get("3PT", "")).split("-")[0] or None
    if m := re.search(r"(\d+) triple-doubles", line):
        expected["TD3"] = m[1]
    if m := re.search(r"([\d.]+)/([\d.]+)/([\d.]+) shooting splits", line):
        expected.update(zip(("FG%", "3P%", "FT%"), m.groups()))
    for made, attempts, stat in re.findall(r"(\d+)/(\d+) (FG|FT)\b", line):
        expected[stat] = made + "-" + attempts
    if not {"PTS", "REB"} <= expected.keys():
        raise ValueError("Unrecognized benchmark line")
    differences = {}
    for k, v in expected.items():
        value = actual.get(k)
        if value is None or (str(value) != v if "-" in v else Decimal(str(value)) != Decimal(v)):
            differences[k] = dict(reference=v, collected=value)
    return dict(status="different" if differences else "matched", fields=sorted(expected), differences=differences)


def build(sources, key, target):
    name, end_year, when, lines = target
    game_year = when.year + (when.month >= 10)
    data = collect(sources, IDS[key], name, 2024, game_year=game_year,
                   season_loader=bird_seasons if IDS[key] == "2335" else None)
    season = [r for r in data.get("seasons", []) if r["endYear"] == end_year]
    game = [r for r in data.get("games", []) if r["dateET"] == when.isoformat()]
    data["benchmark"] = dict(id=key, seasonEndYear=end_year, gameDate=when.isoformat(),
                             season=compare(lines[0], season[0] if len(season) == 1 else None),
                             game=compare(lines[1], game[0] if len(game) == 1 else None))
    if not game:
        supplement, source = historical_game(IDS[key], when)
        if supplement:
            data["historicalGame"] = supplement
            data["sources"]["historicalGame"] = source
            data["benchmark"]["manualGame"] = compare(lines[1], supplement)
    return data


def historical_game(player_id, when):
    # Explicit manual evidence is kept separate from automated collection and reconciliation.
    with Path(__file__).with_name("historical-games.csv").open(encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if row["espnId"] == player_id and row["dateET"] == when.isoformat():
                return dict(dateET=row["dateET"], team=row["team"], opponent=row["opponent"],
                            phase=row["phase"], stats={k: int(row[k]) for k in ("PTS", "REB", "AST", "STL") if row[k]},
                            source="historicalGame"), dict(url=row["url"], checkedOn=row["checkedOn"], method="manual")
    return None, None


def report(summary):
    lines = ["# NBA benchmark · first 20", "",
             "The season and game columns compare the numeric fields in sections 4 and 5 of the research bank.",
             "Manual evidence is reported separately and does not count as automatic coverage.",
             "The game log check compares regular appearances and scoring, rebounding and assist averages",
             "for the season containing the featured game. It does not validate every playoff game or award.", "",
             "| Athlete | Season | Game | Regular log | Seasons | Games | Notes |",
             "| --- | --- | --- | --- | ---: | ---: | --- |"]
    for row in summary:
        if "error" in row:
            lines.append(f"| {row['id']} | error | — | — | — | — | {row['error']} |")
            continue
        lines.append(f"| [{row['name']}]({row['id']}.json) | {row['season']} | {row['game']} | "
                     f"{row['regularSeasonCheck']} | {row['seasons']} | {row['games']} | "
                     + " / ".join(row["issues"]) + " |")
    lines += ["", "## Coverage", ""]
    for field in ("season", "game", "regularSeasonCheck"):
        lines.append(f"- {field} · {sum(row.get(field) == 'matched' for row in summary)} automated matches out of {len(summary)}")
    lines += ["", "All memberships, honours and numbers from Wikidata remain claims for editorial verification.",
              "Missing coverage is never a zero. Evidence files contain no generated hints.", ""]
    return "\n".join(lines).encode()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=ROOT / ".research/nba")
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    out = args.directory / "first-20"
    entries = targets(REFERENCE.read_text(encoding="utf-8"))
    summary = []
    for key in IDS:
        sources = Sources(args.directory / "cache", offline=args.offline)
        try:
            data = build(sources, key, entries[key])
        except (OSError, HTTPException, KeyError, ValueError, TypeError) as error:
            print(key, type(error).__name__, str(error))
            summary.append(dict(id=key, error=str(error)))
            continue
        write(out / f"{key}.json", encode(data))
        checks = data["benchmark"]
        summary.append(dict(id=key, name=entries[key][0], espnId=IDS[key],
                            seasons=len({r["endYear"] for r in data.get("seasons", [])}), games=len(data.get("games", [])),
                            season=checks["season"]["status"], game=("manual " + checks["manualGame"]["status"]
                            if "manualGame" in checks else checks["game"]["status"]),
                            regularSeasonCheck=data.get("regularSeasonCheck", "unavailable"),
                            issues=data["issues"]))
        print(key, entries[key][0], checks["season"]["status"], checks["game"]["status"], data["issues"])
    write(out / "summary.json", encode(summary))
    write(out / "report.md", report(summary))
    return int(any("error" in row or row["season"] != "matched" or
                   row["game"] not in ("matched", "manual matched") or
                   any(issue.startswith("wikidata:") for issue in row["issues"]) for row in summary))


if __name__ == "__main__":
    raise SystemExit(main())
