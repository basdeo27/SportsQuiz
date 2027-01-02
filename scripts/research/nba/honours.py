"""Collect pinned season award results separately from offline hint generation."""
import argparse
import csv
import io
import json
from pathlib import Path
from urllib.parse import quote

from .benchmark import IDS, SEASON_CSV
from .collector import ROOT
from ..sources import Sources, encode, write
from .wikidata import claims

TABLES = {"awards": "Player Award Shares", "allStars": "All-Star Selections",
          "teams": "End of Season Teams"}
AWARDS = {"nba mvp": "regular-season MVP", "nba dpoy": "Defensive Player of the Year",
          "nba roy": "Rookie of the Year", "nba mip": "Most Improved Player",
          "nba smoy": "Sixth Man of the Year", "nba clutch_poy": "Clutch Player of the Year"}


def load_tables(sources):
    tables = {}
    for key, title in TABLES.items():
        url = SEASON_CSV.rsplit("/", 1)[0] + "/" + quote(title) + ".csv"
        tables[key] = list(csv.DictReader(io.StringIO(sources.get(key, url, csv=True))))
    return tables


def extract(tables, player_id, cutoff):
    results = {}
    for key, rows in tables.items():
        for row in rows:
            if row["player_id"] != player_id or int(row["season"]) > cutoff:
                continue
            if key == "awards":
                label = AWARDS.get(row["award"]) if row["winner"] == "TRUE" else None
            elif row["lg"] != "NBA":
                continue
            elif key == "allStars":
                label = "All-Star selection"
            else:
                label = "All-NBA selection" if row["type"] == "All-NBA" else None
            if label:
                results.setdefault(label, set()).add(int(row["season"]))
    return {label: sorted(years) for label, years in results.items()}


def reference_id(data, cache):
    entity_source = data["sources"]["entity"]
    stored = Sources(cache, offline=True)
    entity = stored.get("entity", entity_source["url"])["entities"][data["wikidata"]["id"]]
    if stored.records["entity"]["sha256"] != entity_source["sha256"]:
        raise ValueError("Wikidata snapshot changed. Rebuild the dossier first.")
    ids = {v.split("/")[-1] for _, v in claims(entity, "P2685")}
    if len(ids) != 1 or {v for _, v in claims(entity, "P3685")} != {data["player"]["espnId"]}:
        raise ValueError("Missing or ambiguous player identity")
    return ids.pop()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=ROOT / ".research/nba")
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    cache = args.directory / "cache"
    sources = Sources(cache, offline=args.offline)
    tables = load_tables(sources)
    players = {}
    for key, espn_id in IDS.items():
        data = json.loads((args.directory / "first-20" / f"{key}.json").read_bytes())
        if data["player"]["espnId"] != espn_id:
            raise ValueError(f"{key}: roster mismatch")
        ref = reference_id(data, cache)
        cutoff = data["seasonEndYear"]
        players[espn_id] = dict(referenceId=ref, cutoff=cutoff, results=extract(tables, ref, cutoff))
    write(args.directory / "honours.json", encode(dict(sources=sources.records, players=players)))
    print(f"Collected NBA honours for {len(players)} players.")


if __name__ == "__main__":
    main()
