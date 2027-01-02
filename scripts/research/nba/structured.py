"""Project selected evidence onto the daily quiz's existing player-facing types."""
import csv
from datetime import date
from pathlib import Path

from .hints import MONTHS, STAGES, extra_stat, generate, season_label

HISTORY = {
    "champions": "https://www.nba.com/news/history-nba-champions",
    "finalsMvp": "https://www.nba.com/news/history-finals-mvp-winners",
    "olympics": "https://en.wikipedia.org/wiki/List_of_Olympic_medalists_in_basketball",
}


def history():
    def rows(name):
        with Path(__file__).with_name(f"historical-{name}.csv").open(encoding="utf-8") as f:
            return list(csv.DictReader(f))
    return rows("finals"), rows("olympics")


def cabinet(data, evidence, records):
    pid = data["player"]["espnId"]
    cutoff = data["seasonEndYear"]
    finals, olympics = records
    years = {}
    refs = []
    for row in finals:
        end = int(row["endYear"])
        if end > cutoff or pid not in row["championEspnIds"].split():
            continue
        if not any(s["team"] == row["team"] and s["endYear"] == end and s["games"]
                   and not s.get("aggregate") for s in data["seasons"]):
            raise ValueError(f"Conflicting championship record for {pid} in {end}")
        years.setdefault("NBA championships", set()).add(end)
        if pid == row["finalsMvpEspnId"]:
            years.setdefault("NBA Finals MVP", set()).add(end)
    if years:
        refs.extend(["champions", "seasons"])
    if "NBA Finals MVP" in years:
        refs.append("finalsMvp")
    medals = {}
    for row in olympics:
        edition = int(row["edition"])
        # Tokyo 2020 took place in summer 2021.
        if (2021 if edition == 2020 else edition) <= cutoff and pid in row["espnIds"].split():
            colour = row["medal"]
            if colour not in ("GOLD", "SILVER", "BRONZE") or medals.setdefault(edition, colour) != colour:
                raise ValueError("Invalid Olympic medal record")
    entries = []
    for label, values in evidence["seasons"].items():
        years[label] = {y for y in values if y <= cutoff}
    for label, values in years.items():
        if not values:
            continue
        kind = "ALL_STAR" if label == "All-Star selection" else "TROPHY"
        name = {"All-Star selection": "NBA All-Star selections", "All-NBA selection": "All-NBA selections",
                "regular-season MVP": "NBA regular-season MVP"}.get(label, label)
        entry = dict(kind=kind, name=name, count=len(values))
        if not label.endswith("selection"):
            entry["detail"] = " · ".join(map(str, sorted(values)))
        entries.append(entry)
    if medals:
        refs.append("olympics")
        breakdown = [dict(medal=c, count=list(medals.values()).count(c))
                     for c in ("GOLD", "SILVER", "BRONZE") if c in medals.values()]
        entries.append(dict(kind="MEDALS", name="Olympic basketball medals", count=len(medals), medals=breakdown))
    if not entries:
        raise ValueError("Empty honours board")
    evidence.update(awardYears={k: sorted(v) for k, v in years.items()}, olympicEditions=medals)
    label = f"Selected career accomplishments through summer {cutoff}"
    return dict(type="ACCOMPLISHMENTS", accomplishments=dict(label=label, entries=entries)), refs


def stat_line(data, evidence, season):
    if season:
        row, = (s for s in data["seasons"] if s["endYear"] == evidence["seasonEnd"]
                and s["team"] == evidence["team"] and not s.get("aggregate"))
        label = (f'{season_label(row["endYear"])} · {row["team"]} · NBA regular season · '
                 f'{row["games"]} games · Per game')
        numbers = row["perGame"]
    else:
        if evidence["manual"]:
            row = data["historicalGame"]
        else:
            row, = (g for g in data["games"] if g["eventId"] == evidence["eventId"])
        played = date.fromisoformat(row["dateET"])
        label = (f'{played.day} {MONTHS[played.month-1]} {played.year} · NBA {STAGES[row["phase"]]} · '
                 f'{row["team"]} vs {row["opponent"]}')
        if not evidence["manual"]:
            label += f' · {row["teamScore"]}–{row["opponentScore"]}'
        numbers = row["stats"]
    stats = [dict(name=k, value=f"{numbers[k]:.1f}" if season else str(numbers[k])) for k in ("PTS", "REB", "AST")]
    extra = extra_stat(row if season else dict(extraStats=row.get("extraStats") or numbers), season)
    if extra:
        stats.append(dict(name=extra[0], value=extra[1]))
    pct = row.get("fieldGoalPct")
    if season and type(pct) in (float, int) and 0 <= pct <= 100:
        stats.append(dict(name="FG%", value=f"{pct:.1f}"))
    return dict(type="STAT_LINE", statLine=dict(label=label, stats=stats))


def present(hint, data, records):
    kind, evidence = hint["category"], hint["evidence"]
    if kind in ("season_stats", "game_stats"):
        return stat_line(data, evidence, kind == "season_stats")
    if kind == "trophies":
        board, refs = cabinet(data, evidence, records)
        hint["refs"] = list(dict.fromkeys(hint["refs"] + refs))
        hint["note"] = "Selected playing honours. All-Star counts are selections. Finals and Olympic records are manually sourced where included."
        return board
    if kind in ("timeline", "jersey"):
        return dict(type="TEXT", value=hint["text"])
    raise ValueError(f"Unknown category {kind}")


def display(hint):
    if hint["type"] == "TEXT":
        return [hint["value"]]
    if hint["type"] == "STAT_LINE":
        line = hint["statLine"]
        return [line["label"], " · ".join(f'{s["value"]} {s["name"]}' for s in line["stats"])]
    board = hint["accomplishments"]
    lines = [board["label"]]
    for entry in board["entries"]:
        detail = entry.get("detail") or " · ".join(
            f'{m["count"]} {m["medal"].lower()}' for m in entry.get("medals", []))
        lines.append(f'{entry["count"]}× {entry["name"]}' + (f" ({detail})" if detail else ""))
    return lines


def select(data, cutoff, aliases):
    """Project collector rows without benchmark game or jersey overrides."""
    records = dict(data.get("sources", {}))
    rows = [dict(s, perGame=s.get("perGame") or {}, source="seasons")
            for s in data.get("seasons", []) if type(s.get("endYear")) is int
            and s["endYear"] <= cutoff and (s.get("games") or 0) > 0]
    logs = []
    for game in data.get("games", []):
        if not all(game.get(k) for k in ("eventId", "team", "opponent", "stats", "phase")):
            continue
        try:
            date.fromisoformat(game.get("dateET"))
        except (TypeError, ValueError):
            continue
        logs.append(dict(game, source="games"))
    wiki = data.get("wikidata") or {}
    memberships = [c for c in wiki.get("memberships", []) if c.get("statement")
                   and min(c.get("startYears") or [cutoff]) <= cutoff]
    statements = [c for c in wiki.get("jerseyStatements", []) if c.get("statement")]
    honours = data.get("honours") or {}
    if honours.get("cutoff", 0) >= cutoff:
        honours = dict(honours, cutoff=cutoff)
    scoped = dict(data, sources=records, seasons=rows, seasonEndYear=cutoff, games=logs,
                  gameLogEndYear=data.get("gameLogEndYear", cutoff), historicalGame=None, historicalJersey=None)
    scoped.update(wikidata=dict(wiki, memberships=memberships, jerseyStatements=statements), honours=honours)
    hints, gaps = generate(scoped, aliases)
    finals = history() if any(h["category"] == "trophies" for h in hints) else ([], [])
    records.update({key: dict(url=url, method="manual") for key, url in HISTORY.items()})
    selected = []
    for hint in hints:
        try:
            card = present(hint, scoped, finals)
        except ValueError:
            gaps[hint["category"]] = "Conflicting evidence"
            continue
        selected.append(dict(hint, dailyHint=card))
    return selected, gaps, records
