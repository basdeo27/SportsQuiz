"""Recreate the NHL reference benchmark from public records, without AI."""
import argparse
from urllib.error import URLError

from ..common import normalize, spoiler
from ..drafts import export
from ..sources import Sources, encode, write
from . import medals
from .collector import BASE, CUTOFF, game_record, players, profile, reference
from .hints import cards, honours, matches, seasons, stats


def dossier(cache, name, section, podiums):
    data = profile(cache, name)
    pid = data["playerId"]
    year, season_text, date, game_text = reference(section)
    records = seasons(data)
    selected, = [r for r in records if r["endYear"] == year]
    place = season_text.split(", ", 1)[1].split(":")[0]
    if not normalize(selected["team"]).startswith(normalize(place)) or not matches(season_text, selected["stats"]):
        raise ValueError("Season reference differs")
    international = "Olympic" in game_text
    stage = 3 if 4 <= date.month <= 6 else 2
    game = game_record(cache, pid, date, stage, international)
    game["stats"] = stats(game["player"], data["position"] == "G", False)
    if not international and not matches(game_text, game["stats"]):
        raise ValueError("Game reference differs")
    board, awards, olympics = honours(data, name, podiums)
    return dict(player=dict(name=name, nhlId=str(pid), position=data["position"]), seasons=records,
                selected=selected, game=game, awards=awards, medals=olympics, sources=dict(cache.records),
                checks=dict(season="matched", game="Olympic reference" if international else "matched")), board


def build(directory, offline):
    cache = Sources(directory / "cache", offline=offline)
    podiums = medals.podiums(cache.get("olympics", medals.URL, html=True), CUTOFF)
    batch = dict(strategy="deterministic", version=2, league="NHL", status="DRAFT", subjects=[],
                 candidates=[], gaps={}, sharedSources=dict(cache.records))
    report = ["# NHL benchmark · June 2024", "", "Reference seasons and game dates guide selection.",
              "Checks compare numeric lines. Milestones and Olympic game performances need separate review.", "",
              "| Player | Position | Season | Game | Drafts |", "|---|---|---|---|---:|"]
    for key, name, section in players():
        cache.records.clear()
        try:
            data, board = dossier(cache, name, section, podiums)
        except (ValueError, KeyError, URLError, FileNotFoundError) as error:
            batch["gaps"][key] = str(error)
            report.append(f"| {name} | — | Review required | {error} | 0 |")
            continue
        pid = data["player"]["nhlId"]
        if data["medals"]:
            data["sources"].update(batch["sharedSources"])
        write(directory / "first-20" / f"{key}.json", encode(data))
        batch["subjects"].append(dict(id=pid, name=name, benchmarkId=key, sources=data["sources"]))
        count = 0
        for category, daily, refs, note in cards(data, board):
            if spoiler(encode(daily).decode(), name):
                batch["gaps"].setdefault(key, []).append(f"{category} spoiler")
                continue
            batch["candidates"].append(dict(index=len(batch["candidates"]), athleteId=pid, category=category,
                                            dailyHint=daily, refs=refs, note=note))
            count += 1
        report.append(f'| {name} | {data["player"]["position"]} | matched | {data["checks"]["game"]} | {count} |')
    export(batch, directory / "deterministic")
    write(directory / "first-20/report.md", ("\n".join(report) + "\n").encode())
    return batch


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    batch = build(BASE, args.offline)
    print(f'{len(batch["subjects"])} players, {len(batch["candidates"])} cards. See {BASE / "first-20/report.md"}')
    if batch["gaps"] or len(batch["subjects"]) != 20:
        raise SystemExit(f'Check incomplete evidence: {batch["gaps"]}')


if __name__ == "__main__":
    main()
