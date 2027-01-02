"""Generate private editorial drafts from the cached first-20 NBA dossiers."""
import argparse
import csv
import hashlib
import json
from pathlib import Path

from .benchmark import IDS
from .collector import ROOT, ROSTER
from .hints import CATEGORIES, generate, spoiler
from .structured import HISTORY, display, history, present
from ..drafts import export
from ..sources import write

TITLES = dict(zip(CATEGORIES, ("Season averages", "Single game", "Jersey", "Selected honours", "Career timeline")))


def build(directory):
    roster = {p["id"]: p["answers"] for p in json.loads(ROSTER.read_bytes())}
    awards = json.loads((directory / "honours.json").read_bytes())
    with Path(__file__).with_name("historical-jerseys.csv").open(encoding="utf-8") as f:
        jerseys = {item["espnId"]: item for item in csv.DictReader(f)}
    records = history()
    shared = {k: dict(url=v, method="manual") for k, v in HISTORY.items()}
    batch = dict(strategy="deterministic", version=2, status="DRAFT", subjects=[], candidates=[], gaps={},
                 sharedSources={**awards["sources"], **shared})
    for key, pid in IDS.items():
        raw = (directory / "first-20" / f"{key}.json").read_bytes()
        data = json.loads(raw)
        if data["player"]["espnId"] != pid or data["benchmark"]["id"] != key:
            raise ValueError(f"{key}: mismatched dossier")
        data["honours"] = awards["players"].get(pid, {})
        if pid in jerseys:
            row = jerseys[pid]
            data["historicalJersey"] = row
            data["sources"]["historicalJersey"] = dict(url=row["url"], checkedOn=row["checkedOn"], method="manual")
        batch["subjects"].append(dict(id=pid, name=data["player"]["name"], benchmarkId=key,
                                      dossierSha256=hashlib.sha256(raw).hexdigest(), sources=data["sources"]))
        data["sources"] = {**data["sources"], **awards["sources"]}
        hints, gaps = generate(data, roster.get(pid, []))
        for hint in hints:
            daily = present(hint, data, records)
            if any(spoiler(line, data["player"]["name"], roster.get(pid, [])) for line in display(daily)):
                gaps[hint["category"]] = "Possible answer disclosure"
                continue
            hint["dailyHint"] = daily
            batch["candidates"].append(dict(index=len(batch["candidates"]), athleteId=pid, **hint))
        if gaps:
            batch["gaps"][pid] = gaps
    return batch


def markdown(batch):
    options = batch["candidates"]
    def manual_record(h):
        return bool(h["evidence"].get("manual") or set(h["refs"]).intersection(HISTORY))

    manual = sum(map(manual_record, options))
    lines = ["# NBA · Deterministic hint review", "",
             f"{len(options)} of {len(batch['subjects'])*len(CATEGORIES)} drafts · {manual} using manual source records.",
             "", "Only the blockquotes are player-facing. All drafts need editorial review. Difficulty is provisional.",
             "", "| Category | Drafts | Manual evidence |", "| --- | ---: | ---: |"]
    for key, title in TITLES.items():
        rows = [h for h in options if h["category"] == key]
        lines.append(f"| {title} | {len(rows)} | {sum(map(manual_record, rows))} |")
    for player in batch["subjects"]:
        name, pid = player["name"], player["id"]
        sources = {**batch["sharedSources"], **player["sources"]}
        lines += ["", f"## {name}", "", f"[Evidence dossier](../first-20/{player['benchmarkId']}.json)"]
        by_kind = {o["category"]: o for o in options if o["athleteId"] == pid}
        for key, title in TITLES.items():
            lines += ["", f"### {title}", ""]
            if key not in by_kind:
                lines.append("Skipped · " + batch["gaps"][pid][key])
                continue
            hint = by_kind[key]
            links = " · ".join(f'[{ref}](<{sources[ref]["url"]}>)' for ref in hint["refs"])
            lines += ["  \n".join("> " + part for part in display(hint["dailyHint"])), "", "**" + hint["difficulty"] + "** · " + hint["note"], "", links]
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=ROOT / ".research/nba")
    directory = parser.parse_args().directory
    batch = build(directory)
    out = directory / "deterministic"
    export(batch, out)
    write(out / "review.md", markdown(batch).encode())
    print(f"{len(batch['candidates'])} drafts for {len(batch['subjects'])} players. Review {out / 'review.md'}")
    if batch["gaps"]:
        print(batch["gaps"])


if __name__ == "__main__":
    main()
