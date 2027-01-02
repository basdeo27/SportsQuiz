"""Five evidence-only NBA draft generators. No model, network or reference answers."""
import re
from datetime import date
from decimal import Decimal

from ..common import season_label, span, spoiler, timeline

CATEGORIES = ("season_stats", "game_stats", "jersey", "trophies", "timeline")
STAGES = {"regular": "regular season", "play_in": "play-in", "playoffs": "playoffs"}
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


def line(stats):
    return " · ".join(f"{stats[k]} {k}" for k in ("PTS", "REB", "AST"))


def extra_stat(row, per_game=False):
    stats = row.get("extraStats", {})
    for field in ("BLK", "STL"):
        raw = str(stats.get(field, ""))
        if re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", raw) and (2 if per_game else 4) <= float(raw) <= 20:
            return field, raw
    if not per_game:
        for field in ("3PT", "FG", "FT"):
            pair = re.fullmatch(r"(\d+)-(\d+)", str(stats.get(field, "")))
            if pair and (6 if field == "3PT" else 15) <= int(pair[1]) <= int(pair[2]) <= 70:
                return field, f"{pair[1]}/{pair[2]}"
    return None


def extra(row, per_game=False):
    stat = extra_stat(row, per_game)
    return f" · {stat[1]} {stat[0]}" if stat else ""


def rank(stats):
    # Integer-like decimal weights keep rankings stable for tenths of a point.
    return sum(Decimal(str(stats[k])) * weight for k, weight in (("PTS", 10), ("REB", 12), ("AST", 15)))


def valid_stats(stats):
    return all(type(stats.get(k)) in (int, float) and 0 <= stats[k] <= limit
               for k, limit in (("PTS", 150), ("REB", 80), ("AST", 60)))


def draft(text, difficulty, note, refs, **evidence):
    return dict(text=text, difficulty=difficulty, note=note, refs=refs, evidence=evidence)


def seasons(data):
    valid = [s for s in data["seasons"] if s.get("team") and not s.get("aggregate")
             and s["games"] >= 40 and s["endYear"] <= data["seasonEndYear"] and valid_stats(s["perGame"])]
    for s in sorted(valid, key=lambda s: (-rank(s["perGame"]), -s["games"], s["endYear"], s["team"])):
        text = (f'{season_label(s["endYear"])} · {s["team"]} · NBA regular season, {s["games"]} games. '
                f'Per game: {line(s["perGame"])}{extra(s, True)}.')
        yield draft(text, "Medium", "Highest weighted points, rebounds and assists among eligible team seasons (40+ games).",
                    [s["source"]], seasonEnd=s["endYear"], team=s["team"])


def games(data):
    eligible = []
    for g in data.get("games", []):
        if g["phase"] not in STAGES or not valid_stats(g["stats"]):
            continue
        if any(type(v) is not int for v in g["stats"].values()):
            continue
        if not all(type(g.get(k)) is int and g[k] > 0 for k in ("teamScore", "opponentScore")):
            continue
        if g["teamScore"] == g["opponentScore"] or g["stats"]["PTS"] > g["teamScore"]:
            continue
        played = date.fromisoformat(g["dateET"])
        if played.year + (played.month >= 10) != data["gameLogEndYear"]:
            continue
        eligible.append(g)
    ordered = sorted(eligible, key=lambda g: (-rank(g["stats"]), g["dateET"], g["eventId"]))
    if not ordered and data.get("historicalGame"):
        g = data["historicalGame"]
        if g["phase"] in STAGES and valid_stats(g["stats"]):
            ordered = [g]
    for g in ordered:
        played = date.fromisoformat(g["dateET"])
        if played.year + (played.month >= 10) > data["seasonEndYear"]:
            continue
        stamp = f"{played.day} {MONTHS[played.month - 1]} {played.year}"
        manual = g["source"] == "historicalGame"
        score = "" if manual else f', {g["teamScore"]}–{g["opponentScore"]}'
        text = (f'{stamp} · NBA {STAGES[g["phase"]]} · {g["team"]} vs {g["opponent"]}{score}. '
                f'{line(g["stats"])}{extra(g)}.')
        note = ("Manually sourced box score. No full log available." if manual else
                "Selected from available games by weighted points, rebounds and assists. Scores list the player’s team first.")
        if not manual and data.get("regularSeasonCheck") != "matched":
            note += " Incomplete regular-season log."
        yield draft(text, "Medium", note, [g["source"]], date=g["dateET"], eventId=g.get("eventId"),
                    manual=manual)


def spells(data):
    return timeline(sorted((s for s in data["seasons"] if s["endYear"] <= data["seasonEndYear"]
                            and not s.get("aggregate")), key=lambda s: s["endYear"]))


def jerseys(data):
    wiki = data.get("wikidata", {})
    teams = spells(data)
    links = {}

    def add(qid, number, statement):
        name = wiki.get("labels", {}).get(qid, {}).get("name")
        if name and re.fullmatch(r"[0-9]{1,2}", str(number)):
            links.setdefault(name, {}).setdefault(str(number), set()).add(statement)

    for claim in wiki.get("memberships", []):
        for number in claim["numbers"]:
            add(claim["id"], number, claim["statement"])
    for claim in wiki.get("jerseyStatements", []):
        for team_id in claim["teamIds"]:
            add(team_id, claim["number"], claim["statement"])
    # Prefer the longest documented spell. Team dates do not date individual number changes.
    for team in sorted(teams, key=lambda t: (t["firstEndYear"]-t["lastEndYear"], t["firstEndYear"])):
        name = team["team"]
        if name not in links:
            continue
        numbers = sorted(links[name], key=lambda n: (int(n), n))
        era = ", ".join(span(t) for t in teams if t["team"] == name)
        text = f'NBA · {name} · ' + " and ".join("#"+n for n in numbers)
        yield draft(text, "Medium", f"Team seasons: {era}. Verify number dates and uniform colours before creating an image.",
                    ["entity", "seasons"], team=name, numbers=numbers,
                    statements=sorted(set().union(*links[name].values())), manual=False)
    if data.get("historicalJersey"):
        j = data["historicalJersey"]
        played = date.fromisoformat(j["date"])
        end = played.year + (played.month >= 10)
        if re.fullmatch(r"[0-9]{1,2}", j["number"]) and any(
                t["team"] == j["team"] and t["firstEndYear"] <= end <= t["lastEndYear"] for t in teams):
            yield draft(f'{j["team"]} · {j["date"]} · NBA jersey #{j["number"]}.', "Hard",
                        "Number from a manually checked NBA game book. Single game only.",
                        ["historicalJersey", "seasons"], team=j["team"], numbers=[j["number"]], date=j["date"], manual=True)


def trophies(data):
    honours = data.get("honours", {})
    if honours.get("cutoff") != data["seasonEndYear"]:
        return
    items, refs, years = [], [], {}
    for label, values in sorted(honours["results"].items()):
        selected = sorted({y for y in values if 1947 <= y <= data["seasonEndYear"]})
        if not selected:
            continue
        years[label] = selected
        if label in ("All-Star selection", "All-NBA selection"):
            refs.append("allStars" if label.startswith("All-Star") else "teams")
            items.append(f'{len(selected)} {label}' + ("s" if len(selected) != 1 else ""))
        else:
            refs.append("awards")
            items.append(label + " (" + ", ".join(map(str, selected)) + ")")
    if items:
        text = f'Selected NBA honours through {season_label(data["seasonEndYear"])}: ' + " · ".join(items) + "."
        yield draft(text, "Easy", "Individual awards and selections only. All-Star selections include players who did not appear.",
                    sorted(set(refs)), referenceId=honours["referenceId"], seasons=years)


def timelines(data):
    teams = spells(data)
    if not teams or any(not s["team"] and not s.get("aggregate") for s in data["seasons"]):
        return
    text = f'NBA seasons through {season_label(data["seasonEndYear"])}: ' + " → ".join(
        f'{t["team"]} ({span(t)})' for t in teams) + "."
    yield draft(text, "Easy", "Seasons played. Return spells and gaps are separate. Shared seasons can reflect trades.",
                ["seasons"], spans=teams)


def generate(data, aliases=()):
    hints, gaps = [], {}
    for key, generator in zip(CATEGORIES, (seasons, games, jerseys, trophies, timelines), strict=True):
        reason = "Insufficient evidence"
        for option in generator(data):
            if spoiler(option["text"], data["player"]["name"], aliases):
                reason = "Possible answer disclosure"
                continue
            sources = [data["sources"].get(k, {}) for k in option["refs"]]
            if not all(s.get("url", "").startswith("https://") for s in sources):
                reason = "Missing HTTPS source"
                continue
            if len(option["text"].encode()) > 400 or len(option["note"].encode()) > 220:
                reason = "Clue exceeds review size"
                continue
            hints.append(dict(category=key, source=sources[0]["url"], **option))
            break
        else:
            gaps[key] = reason
    return hints, gaps
