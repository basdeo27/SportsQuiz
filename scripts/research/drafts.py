"""Save private editorial records separately from the player-facing hint payloads."""
from .sources import encode, write


def export(batch, directory):
    cards = {s.get("benchmarkId", s["id"]): [h["dailyHint"] for h in batch["candidates"] if h["athleteId"] == s["id"]]
             for s in batch["subjects"]}
    write(directory / "drafts.json", encode(batch))
    write(directory / "daily-hints.json", encode(cards))
