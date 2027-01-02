"""Assemble validated offline research outputs for one private athlete review."""
from collections import defaultdict
from hashlib import sha256
from copy import deepcopy

from .athlete_hints import DOSSIER_KEYS
from .common import normalize
from .sources import encode

TARGETS = {key: 5 if key in ("quote_about", "quote_by", "moment", "image", "story") else 1
           for key in DOSSIER_KEYS}
DIFFICULTY = dict(quote_about="medium", quote_by="medium", moment="easy",
                  season_stats="medium", game_stats="hard", image="hard", jersey="medium",
                  trophies="easy", timeline="easy", social="hard", story="hard")
EDITORIAL = ("status", "decision", "edit", "notes", "position", "votes", "history")


def draft_id(candidate):
    # Source refresh times can change even when the supporting snapshot is identical.
    stable = deepcopy(candidate)
    evidence = stable["evidence"]
    evidence.pop("retrievedAt", None)
    for source in evidence.get("sources", {}).values():
        source.pop("retrievedAt", None)
    return sha256(encode(stable)).hexdigest()


def assemble(dossier, *, quotes=None, structured=None, creative=None, social=None, previous=None):
    """Accept extract_quotes, select_structured, generate and social_brief results.

    Omitted inputs are unattempted. Ranked moments come from the dossier.
    Difficulty defaults are provisional until editorial review.
    """
    athlete = dossier["stableId"]
    if dossier["identity"]["stable_id"] != athlete:
        raise ValueError("Dossier identity mismatch")
    prior = {row["id"]: row for row in (previous or {}).get("candidates", [])}
    groups = {}
    reasons = defaultdict(list)
    for group, rows in (quotes or {}).items():
        groups["quote_" + group] = [r for r in rows if "transcriptionLead" not in r["flags"]]
    if "moments" in dossier:
        groups["moment"] = dossier["moments"]
    if structured is not None:
        cards, missing = structured
        for key, reason in missing.items():
            groups[key] = []
            reasons[key].append(reason)
        for card in cards:
            groups.setdefault(card["category"], []).append(card)
    if creative is not None:
        if creative["stableId"] != athlete:
            raise ValueError("Creative identity mismatch")
        groups.update(image=[], story=[])
        for row in creative["candidates"]:
            groups[row["category"]].append(row)
        for gap in creative["gaps"]:
            reasons[gap["category"]].append(gap["reason"])
    if social is not None:
        groups["social"] = []
        if "gap" in social:
            reasons["social"].append(social["gap"])
        else:
            groups["social"].append(social)

    candidates, gaps, seen = [], [], set()
    for category, target in TARGETS.items():
        count = 0
        for row in groups.get(category, []):
            if row.get("stableId", athlete) != athlete or row.get("athleteId", athlete) != athlete:
                raise ValueError("Candidate identity mismatch")
            content, evidence = option(category, row)
            if not content or not evidence:
                continue
            key = normalize(content) if isinstance(content, str) else encode(content)
            if not key or key in seen:
                continue
            seen.add(key)
            candidate = dict(athleteId=athlete, category=category, content=content,
                             difficulty=row.get("difficulty") or DIFFICULTY[category],
                             evidence=evidence)
            uid = draft_id(candidate)
            candidate.update(id=uid, status="review")
            old = prior.get(uid, {})
            candidate.update({k: old[k] for k in EDITORIAL if k in old})
            candidates.append(deepcopy(candidate))
            count += 1
            if count == target:
                break
        if count < target:
            reason = "unattempted" if category not in groups else "missing evidence"
            if category in ("story", "image") and reasons[category]:
                reason = "missing drafts"
            gaps.append(dict(category=category, missing=target - count, reason=reason,
                             details=reasons[category]))
    return dict(privateReview=True, stableId=athlete, athlete=dossier["identity"]["canonical_name"],
                targets=TARGETS.copy(), candidates=candidates, gaps=gaps)


def option(category, row):
    """Keep attribution and production context alongside each private draft."""
    if category.startswith("quote_"):
        return row["text"], row if row.get("sourceId") and row.get("url") else None
    if category == "moment":
        brief = " · ".join(row[k] for k in ("date", "opponent", "decisiveAction", "soundCue"))
        return brief, row if row.get("evidenceId") and row.get("source") else None
    if category == "social":
        evidence = row.get("private") or {}
        return row["brief"], evidence if evidence.get("evidenceId") and evidence.get("source") else None
    if category in ("image", "story"):
        evidence = dict(row.get("evidence") or {}, evidenceIds=row.get("evidenceIds"), connection=row.get("connection"))
        return row["text"], evidence if evidence["evidenceIds"] and evidence.get("excerpt") and evidence.get("source", {}).get("url") else None
    return row["dailyHint"], row if row.get("sources") and row.get("evidence") else None
