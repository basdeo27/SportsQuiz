"""NHL daily-card drafts from matched seasons, player box scores and award rosters."""
import re
from decimal import Decimal, ROUND_HALF_UP

from ..common import normalize, season_label, span, timeline
from .collector import CUTOFF


def rate(value, places):
    return str(Decimal(str(value)).quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP))


def stats(row, goalie, season):
    result = {"GP": row["gamesPlayed"]} if season else {}
    if goalie:
        if season:
            result.update({"W": row["wins"], "GAA": rate(row["goalsAgainstAvg"], 2),
                           "SV%": rate(row["savePctg"], 3).removeprefix("0"), "SO": row["shutouts"]})
        else:
            if row["shotsAgainst"] != row["saves"] + row["goalsAgainst"]:
                raise ValueError("Goalie totals do not reconcile")
            result.update(SA=row["shotsAgainst"], SV=row["saves"], GA=row["goalsAgainst"])
    else:
        if row["goals"] + row["assists"] != row["points"]:
            raise ValueError("Point total does not reconcile")
        result.update(G=row["goals"], A=row["assists"], P=row["points"])
        if season and row.get("plusMinus") is not None:
            result["+/-"] = f'{row["plusMinus"]:+d}'
    return {k: str(v) for k, v in result.items()}


def matches(text, values):
    expected = re.findall(r"(?<![\d.])(\d*\.?\d+) (GP|GAA|GA|G|A|P|SV%|SO|W|shots|saves)(?!\w)", text)
    if "penalty-shot G" in text:
        expected.append(("1", "G"))
    if "· +" in text:
        expected.extend((v, "+/-") for v in re.findall(r"· (\+\d+)", text))
    labels = {"shots": "SA", "saves": "SV"}
    return bool(expected) and all(values.get(labels.get(k, k)) == v for v, k in expected)


def honours(profile, name, podiums):
    awards = {}
    for award in profile["awards"]:
        label = award["trophy"]["default"]
        if label == "Lester Patrick Trophy":
            continue  # Contributions to hockey can include non-playing roles.
        years = sorted({r["seasonId"] % 10000 for r in award["seasons"]
                        if r["seasonId"] % 10000 <= CUTOFF})
        if years:
            awards[label] = years
    medals = {k: sorted(v) for k, v in podiums.get(normalize(name), {}).items()}
    entries = [dict(kind="TROPHY", name=k, count=len(v), detail=" · ".join(map(str, v)))
               for k, v in awards.items()]
    if medals:
        entries.append(dict(kind="MEDALS", name="Olympic ice hockey medals", count=sum(map(len, medals.values())),
                            medals=[dict(medal=k, count=len(medals[k]))
                                    for k in ("GOLD", "SILVER", "BRONZE") if k in medals]))
    return dict(label="Selected playing honours through June 2024", entries=entries), awards, medals


def seasons(profile):
    records = sorted((s for s in profile["seasonTotals"] if s["leagueAbbrev"] == "NHL"
                      and s["gameTypeId"] == 2 and s["season"] % 10000 <= CUTOFF and s["gamesPlayed"] > 0),
                     key=lambda s: (s["season"], s["sequence"]))
    return [dict(team=s["teamName"]["default"], games=s["gamesPlayed"], endYear=s["season"] % 10000,
                 stats=stats(s, profile["position"] == "G", True)) for s in records]


def line(label, values):
    return dict(type="STAT_LINE", statLine=dict(label=label, stats=[dict(name=k, value=v) for k, v in values.items()]))


def cards(dossier, board):
    selected = dossier["selected"]
    season = f'{season_label(selected["endYear"])} · {selected["team"]} · NHL regular season'
    yield "season_stats", line(season, selected["stats"]), ["seasons"], "Regular-season team totals and rates."
    game = dossier["game"]
    phase = "playoffs" if game["stage"] == 3 else "regular season"
    label = (f'{game["date"]} · NHL {phase} · {game["team"]} vs {game["opponent"]} · '
             f'{game["teamScore"]}–{game["opponentScore"]}')
    alternate = dossier["checks"]["game"] == "Olympic reference"
    note = ("NHL alternative from the same season. Olympic performance requires a separate source."
            if alternate else "Matched by game date. Score shows the athlete’s team first.")
    yield "game_stats", line(label, game["stats"]), ["games", "box"], note
    number = game["player"].get("sweaterNumber")
    if type(number) is int and 0 <= number <= 99:
        jersey = f'NHL · {game["team"]} · #{number}'
        yield "jersey", dict(type="TEXT", value=jersey), ["box"], f'Number verified for {game["date"]} only.'
    if board["entries"]:
        refs = ["seasons"] + (["olympics"] if dossier["medals"] else [])
        yield "trophies", dict(type="ACCOMPLISHMENTS", accomplishments=board), refs, "Selected NHL awards and Olympic squad medals."
    route = " → ".join(f'{s["team"]} ({span(s)})' for s in timeline(dossier["seasons"]))
    yield "timeline", dict(type="TEXT", value=f"NHL through June {CUTOFF} · {route}"), ["seasons"], "Regular-season appearances. Shared years can indicate trades."
