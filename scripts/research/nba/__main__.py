"""Collect one athlete locally. Usage: python3 -m scripts.research.nba --espn-id 1966 --season 2024"""
import argparse
import json
from pathlib import Path
import sys
from .collector import ROOT, ROSTER, collect
from . import espn
from ..sources import Sources, encode, write


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--espn-id", required=True)
    parser.add_argument("--name", help="Expected ESPN display name for a player outside the roster")
    parser.add_argument("--season", type=int, required=True, help="Season ending year, e.g. 2024 for 2023–24")
    parser.add_argument("--directory", type=Path, default=ROOT / ".research/nba")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--offline", action="store_true", help="Use only saved source responses")
    mode.add_argument("--refresh", action="store_true", help="Refresh the source responses")
    args = parser.parse_args()
    name = next((p["name"] for p in json.loads(ROSTER.read_text()) if p["id"] == args.espn_id), None)
    if name and args.name and espn.normalize(args.name) != espn.normalize(name):
        parser.error("Provided name conflicts with roster")
    if not (name or args.name):
        parser.error("Player outside the active roster. Supply --name as a second identity check.")
    sources = Sources(args.directory / "cache", args.offline, args.refresh)
    try:
        data = collect(sources, args.espn_id, name or args.name, args.season)
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.error(str(error))
    partial = bool(data["issues"])
    suffix = ".partial" if partial else ""
    path = args.directory / f"{args.espn_id}-{args.season}{suffix}.json"
    write(path, encode(data))
    print(path)
    print(f"{len(data.get('seasons', []))} season rows, {len(data.get('games', []))} games, "
          f"{len(data['sources'])} sources. Regular season check: {data.get('regularSeasonCheck', 'unavailable')}")
    for issue in data["issues"]:
        print(issue, file=sys.stderr)
    return 1 if partial else 0


if __name__ == "__main__":
    sys.exit(main())
