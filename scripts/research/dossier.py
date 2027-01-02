"""Run python3 -m scripts.research.dossier NBA 'Player Name' nba:123.

Use --offline to replay cached inputs or --refresh URL to renew one page.
Hint writers can read the versioned JSON directly without running discovery.
"""
import argparse
import re
from dataclasses import asdict
from http.client import HTTPException
from pathlib import Path
from urllib.parse import urlencode

from .classify import classify_passages
from .discovery import discover_sources
from .identity import resolve_player
from .moments import rank_moments
from .nba.wikidata import claims
from .ranking import rank_classified
from .snapshots import collect_discovered
from .sources import Sources, encode, write


DEFAULT_ROOT = Path.home() / ".cache" / "sports-quiz" / "research"


class _Inputs(Sources):
    def __init__(self, directory, offline, refresh, transport):
        super().__init__(directory, offline=offline, transport=transport)
        self.targets = set(refresh)

    def get(self, key, url, **options):
        self.refresh = key in self.targets or url in self.targets
        return super().get(key, url, **options)


def _entity(inputs, player):
    prop, provider = ("P3685", "espn") if player.league == "nba" else ("P739", "nhl")
    pid = player.source_ids[provider]
    query = f'SELECT ?player WHERE {{ ?player wdt:{prop} "{pid}" . }} LIMIT 2'
    url = "https://query.wikidata.org/sparql?" + urlencode(dict(query=query, format="json"))
    matches = inputs.get("lookup", url)["results"]["bindings"]
    if len(matches) != 1:
        raise ValueError("Expected one provider match")
    qid = matches[0]["player"]["value"].split("/")[-1]
    if not re.fullmatch(r"Q[1-9][0-9]*", qid):
        raise ValueError("Invalid entity ID")
    url = f"https://www.wikidata.org/wiki/Special:EntityData/{qid}.json"
    entity = inputs.get("entity", url)["entities"][qid]
    if {str(v) for _, v in claims(entity, prop)} != {pid}:
        raise ValueError("Conflicting provider ID")
    return entity


def build_dossier(league, name, stable_id, *, root=DEFAULT_ROOT, offline=False,
                  refresh=(), transport=None, moment_reviews=None):
    """Validate identity before writing. Cache hits survive partial runs."""
    if offline and refresh:
        raise ValueError("Cannot refresh in offline mode")
    root = Path(root)
    inputs = _Inputs(root / "sources", offline, refresh, transport)
    player = resolve_player(inputs, league, name, stable_id)
    try:
        discovery = discover_sources(player, _entity(inputs, player))
        lookup_gap = None
    except (OSError, HTTPException, ValueError, KeyError, TypeError, AttributeError) as error:
        discovery = discover_sources(player)
        lookup_gap = f"Wikidata identity unavailable ({type(error).__name__})"

    provenance = inputs.records.copy()
    snapshot = collect_discovered(inputs, player, discovery)
    if lookup_gap:
        snapshot["gaps"].append(lookup_gap)
    discovery_status = "partial" if discovery.gaps or lookup_gap else "complete"
    classified = classify_passages(snapshot)
    ranked = rank_classified(snapshot, classified)
    texts = {lead["evidenceId"]: row["text"]
             for lead, row in zip(classified["leads"], snapshot["passages"])}
    if not ranked:
        snapshot["gaps"].append("No rankable facts")
    stages = dict(identity="complete", discovery=discovery_status,
                  collection="partial" if snapshot["failures"] else
                  "complete" if snapshot["sources"] else "empty",
                  extraction="complete" if texts else "empty",
                  classification="complete" if texts else "empty",
                  ranking="complete" if ranked else "empty")
    dossier = dict(schemaVersion=1, identity=asdict(player), stages=stages,
                   provenance=provenance,
                   rankedFacts=[dict(item, text=texts[item["evidenceId"]]) for item in ranked],
                   **snapshot, **classified)
    dossier["identity"]["aliases"] = list(player.aliases)
    if moment_reviews is not None:
        dossier["moments"] = rank_moments(dossier, moment_reviews)
    if not offline:
        write(root / "dossiers" / f"{player.stable_id}.json", encode(dossier))
    return dossier


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("league")
    parser.add_argument("name")
    parser.add_argument("stable_id")
    parser.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--offline", action="store_true")
    mode.add_argument("--refresh", action="append", default=[],
                      help="Repeat for each page URL or profile, seasons, lookup or entity key")
    args = parser.parse_args()
    dossier = build_dossier(**vars(args))
    print(encode(dossier).decode(), end="")


if __name__ == "__main__":
    main()
