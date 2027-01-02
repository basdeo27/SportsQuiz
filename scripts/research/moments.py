"""Rank private editor leads from reviewed passages without fetching media."""
import re
from datetime import date

from .common import normalize, spoiler


def _documented(value, text):
    return isinstance(value, str) and bool(value.strip()) and value in text


def rank_moments(dossier, reviews):
    """Match one reviewed play per evidence ID to its original passage.

    Reviewers supply careerStage, ISO date, opponent, competition and
    decisiveAction. Use exact source wording for match details and any
    soundCue. Supply gameClock and recordingOffset only as explicitly
    labelled times in the passage or its following timing note. Audio availability and rights are unknown.
    """
    passages = {lead["evidenceId"]: row
                for lead, row in zip(dossier["leads"], dossier["passages"])
                if lead["claimType"] != "unverified"}
    identity = dossier["identity"]
    candidates = []
    for review in reviews:
        evidence = review.get("evidenceId")
        row = passages.get(evidence)
        stage = review.get("careerStage")
        if not row or not isinstance(stage, str) or not normalize(stage):
            continue
        text = row["text"]
        details = {key: review.get(key) for key in
                   ("date", "opponent", "competition", "decisiveAction")}
        if not all(_documented(value, text) for value in details.values()):
            continue
        try:
            day = date.fromisoformat(details["date"])
        except ValueError:
            continue
        if day.isoformat() != details["date"]:
            continue
        cue = review.get("soundCue")
        if not _documented(cue, text):
            cue = "Listen for the commentary immediately after the play"
        risk = spoiler(cue, identity["canonical_name"], identity["aliases"])
        moment = dict(**details, careerStage=stage, evidenceId=evidence,
                      source=row["url"], soundCue=cue, audioStatus="lead",
                      spoilerRisk="high" if risk else "review required")
        # The passage filter excludes colons. Accept a following timing note
        # only when it starts with an explicit label and the review agrees.
        note = row.get("after") or ""
        if re.match(r"(game clock|recording offset):", note, re.I):
            text += " " + note
        for field, label in (("gameClock", "game clock"), ("recordingOffset", "recording offset")):
            match = re.search(rf"\b{label}:\s*((?:\d+:)?\d{{1,2}}:[0-5]\d(?:\.\d+)?)"
                              r"(?![\d:]|\.\d)", text, re.I)
            moment[field] = match[1] if match and match[1] == review.get(field) else None

        stakes = bool(re.search(r"\b(finals?|gold medal|championship|game 7)\b",
                                details["competition"], re.I))
        decisive = bool(re.search(r"\b(overtime|winner|winning|buzzer|clinching)\b",
                                  details["decisiveAction"], re.I))
        priority = (stakes + decisive, bool(moment["recordingOffset"]), bool(moment["gameClock"]))
        candidates.append((priority, moment))

    # Prefer a new career stage at each pick. Collapse retellings of the same match.
    selected, stages, matches = [], set(), set()
    while candidates and len(selected) < 5:
        best = max(candidates, key=lambda pair: (
            normalize(pair[1]["careerStage"]) not in stages, pair[0], pair[1]["evidenceId"]))
        candidates.remove(best)
        moment = best[1]
        key = moment["date"], normalize(moment["opponent"])
        if key not in matches:
            matches.add(key)
            stages.add(normalize(moment["careerStage"]))
            selected.append(moment)
    return selected
