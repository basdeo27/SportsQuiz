"""NHL daily-card drafts from matched seasons, player box scores and award rosters."""
import re
from decimal import Decimal, ROUND_HALF_UP

from ..common import normalize, season_label, span, timeline
from .collector import CUTOFF, select_game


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


def honours(profile, name, podiums, cutoff=CUTOFF):
    awards = {}
    for award in profile["awards"]:
        label = award["trophy"]["default"]
        if label == "Lester Patrick Trophy":
            continue  # Contributions to hockey can include non-playing roles.
        years = sorted({r["seasonId"] % 10000 for r in award["seasons"]
                        if r["seasonId"] % 10000 <= cutoff})
        if years:
            awards[label] = years
    medals = {k: sorted({y for y in v if y <= cutoff})
              for k, v in podiums.get(normalize(name), {}).items() if any(y <= cutoff for y in v)}
    entries = [dict(kind="TROPHY", name=k, count=len(v), detail=" · ".join(map(str, v)))
               for k, v in awards.items()]
    if medals:
        entries.append(dict(kind="MEDALS", name="Olympic ice hockey medals", count=sum(map(len, medals.values())),
                            medals=[dict(medal=k, count=len(medals[k]))
                                    for k in ("GOLD", "SILVER", "BRONZE") if k in medals]))
    return dict(label=f"Selected playing honours through June {cutoff}", entries=entries), awards, medals


def appearances(profile, cutoff):
    records = []
    for raw in profile.get("seasonTotals", []):
        team = (raw.get("teamName") or {}).get("default")
        if (raw.get("leagueAbbrev") == "NHL" and raw.get("gameTypeId") == 2
                and type(raw.get("season")) is int and raw["season"] % 10000 <= cutoff
                and type(raw.get("gamesPlayed")) is int and raw["gamesPlayed"] > 0
                and team and team not in ("Total", "Totals") and not raw.get("aggregate")):
            records.append(raw)
    for raw in sorted(records, key=lambda r: (r["season"], r.get("sequence", 0))):
        yield raw, dict(team=raw["teamName"]["default"], games=raw["gamesPlayed"], endYear=raw["season"] % 10000)


def seasons(profile, cutoff=CUTOFF):
    return [dict(row, stats=stats(raw, profile["position"] == "G", True))
            for raw, row in appearances(profile, cutoff)]


def line(label, values):
    return dict(type="STAT_LINE", statLine=dict(label=label, stats=[dict(name=k, value=v) for k, v in values.items()]))


def cards(dossier, board, cutoff=CUTOFF):
    if dossier.get("selected"):
        selected = dossier["selected"]
        season = f'{season_label(selected["endYear"])} · {selected["team"]} · NHL regular season'
        yield "season_stats", line(season, selected["stats"]), ["seasons"], "Regular-season team totals and rates."
    if dossier.get("game"):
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
    spells = timeline(dossier["seasons"])
    if not spells:
        return
    route = " → ".join(f'{s["team"]} ({span(s)})' for s in spells)
    yield "timeline", dict(type="TEXT", value=f"NHL through June {cutoff} · {route}"), ["seasons"], "Regular-season appearances. Shared years can indicate trades."


def select(profile, sources, name, cutoff, podiums):
    position = profile.get("position")
    goalie = position == "G"
    records = []
    known_role = position in ("G", "C", "L", "R", "D")
    for raw, row in appearances(profile, cutoff):
        records.append(row)
        if not known_role:
            continue
        if goalie and any(type(raw.get(k)) not in (float, int) for k in
                          ("wins", "goalsAgainstAvg", "savePctg", "shutouts")):
            continue
        try:
            values = stats(raw, goalie, True)
        except (KeyError, TypeError, ValueError, ArithmeticError):
            continue
        row["stats"] = values
    ranked = sorted(records, key=lambda r: (-r["games"], r["endYear"], r["team"]))
    selected = next((r for r in ranked if "stats" in r), None)
    years = list(dict.fromkeys(r["endYear"] for r in ranked)) if known_role else []
    game = None
    for candidate, key in select_game(sources, profile["playerId"], years, goalie, cutoff):
        try:
            candidate["stats"] = stats(candidate["player"], goalie, False)
        except (KeyError, TypeError, ValueError):
            continue
        game = candidate
        break
    board, awards, medals = honours(dict(profile, awards=profile.get("awards", [])), name, podiums, cutoff)
    dossier = dict(selected=selected, seasons=records, game=game,
                   medals=medals, checks={"game": "verified"})
    for category, card, refs, note in cards(dossier, board, cutoff):
        evidence = {"position": position}
        if category in ("game_stats", "jersey"):
            refs = [key if ref == "games" else ref for ref in refs]
            evidence.update(eventId=game["eventId"], date=game["date"], stage=game["stage"],
                            sampleSize=game["sampleSize"])
        elif category == "trophies":
            evidence.update(awards=awards, medals=medals)
        yield dict(category=category, dailyHint=card, refs=refs, note=note, evidence=evidence)
