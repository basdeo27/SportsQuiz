"""Select daily cards for a resolved player. Only dailyHint is public."""
import re

from .common import spoiler
from .nba import hints, structured
from .nhl import hints as hockey


def select_structured(player, data, cutoff, *, sources=None, podiums=None):
    """Use an NBA collector dossier or an NHL landing profile and injected Sources."""
    if player.league == "nba":
        if str(data["player"]["espnId"]) != player.source_ids["espn"]:
            raise ValueError("NBA player mismatch")
        options, gaps, records = structured.select(data, cutoff, player.aliases)
    elif player.league == "nhl":
        if str(data["playerId"]) != player.source_ids["nhl"]:
            raise ValueError("NHL player mismatch")
        options = hockey.select(data, sources, player.canonical_name, cutoff, podiums or {})
        gaps, records = {}, sources.records
    else:
        raise ValueError("Unsupported league")

    candidates = []
    for option in options:
        category = option["category"]
        lines = structured.display(option["dailyHint"])
        if any(re.search(r"https?://|www\.", line, re.I) or spoiler(line, player.canonical_name, player.aliases)
               for line in lines):
            gaps[category] = "Possible answer disclosure"
            continue
        refs = {key: records.get(key, {}) for key in option["refs"]}
        if not refs or not all(record.get("url", "").startswith("https://") for record in refs.values()):
            gaps[category] = "Missing HTTPS source"
            continue
        candidates.append(dict(option, athleteId=player.stable_id, sources=refs))
    missing = set(hints.CATEGORIES) - {c["category"] for c in candidates}
    return candidates, {key: gaps.get(key, "Insufficient evidence") for key in hints.CATEGORIES if key in missing}
