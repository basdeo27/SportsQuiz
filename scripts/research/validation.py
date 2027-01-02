"""Offline gate between assemble() and private review.

Pass independent extract_quotes(), select_structured() and social_brief()
results and the classified dossier from the same run. Missing references
and paraphrases outside the supported grammar need human verification.
"""
from copy import deepcopy
import re
from urllib.parse import urlsplit

from .assemble import option


def _source(url):
    if not isinstance(url, str) or any(c.isspace() for c in url):
        return False
    try:
        parsed = urlsplit(url)
        return parsed.scheme == "https" and bool(parsed.hostname)
    except ValueError:
        return False


# Keep the position of each fact. Matching a bag of numbers would allow
# swapping goals and assists or attributing a different year's total.
_FIELDS = {
    "date": r"\d{4}-\d\d-\d\d|(?:19|20)\d\d|january|february|march|april|may|june|july|august|september|october|november|december",
    "qualifier": r"more than|less than|at least|at most|up to|over|under|nearly|almost|about|approximately|around|exactly|reportedly",
    "currency": r"usd|cad|eur|gbp|dollars?|euros?|pounds?",
    "number or total": r"\d+(?:,\d{3})*(?:\.\d+)?|one|two|three|four|five|six|seven|eight|nine|ten",
    "unit": r"charit(?:y|ies)|organizations?|points?|goals?|assists?|games?|saves?|rebounds?|miles?|km|metres?|million|thousand|billion|percent",
    "award type": r"(?:(?:regular[- ]season|finals|playoff) )?(?:mvp|most valuable player)|(?:hart|conn smythe|vezina|calder) trophy|stanley cup|championships?|gold|silver|bronze",
    "role": r"(?:executive |co-)?producer|co-host|host|director|presenter|narrator|guest|produced|hosted|directed",
}
_FACT = re.compile(r"[$€£%]|\b(?:" + "|".join(_FIELDS.values()) + r")\b", re.I)


def _claims(text, athlete):
    text = " ".join(text.casefold().split()).rstrip(".")
    for subject in (athlete.casefold(), "this player", "the player", "he", "she", "they"):
        if text.startswith(subject + " "):
            text = text[len(subject)+1:]
            break
    facts = {}

    def capture(match):
        token = match[0]
        field = next((key for key, pattern in _FIELDS.items() if re.fullmatch(pattern, token)),
                     "unit" if token == "%" else "currency")
        token = {"over": "more than", "under": "less than", "around": "about",
                 "approximately": "about"}.get(token, token)
        facts.setdefault(field, []).append(token)
        return " " if field == "qualifier" else " # "

    frame = " ".join(_FACT.sub(capture, text).split())
    return re.sub(r"\ban #", "a #", frame), facts, text


def _compare(text, excerpt, athlete):
    frame, claims, wording = _claims(text, athlete)
    original, facts, source = _claims(excerpt, athlete)
    changes = [key for key in _FIELDS if claims.get(key) != facts.get(key)]
    if wording and wording == source:
        return "verified", []
    reasons = [key + " differs from passage" for key in changes]
    if ("currency" in claims and "currency" not in facts
            and any(u.startswith("charit") for u in facts.get("unit", []))
            and "number or total" in claims
            and claims.get("number or total") == facts.get("number or total")):
        return "rejected", ["Charity count used as currency"]
    if changes and frame == original and (
            claims.keys() - {"qualifier"} == facts.keys() - {"qualifier"}
            or "currency" in changes):
        return "rejected", reasons
    return "unresolved", reasons or ["Wording needs verification"]


def _check(row, batch, dossier, quotes, structured, social):
    category, content, evidence = row["category"], row["content"], row.get("evidence")
    athlete = batch["stableId"]
    if not evidence or not content:
        return "unresolved", ["Missing content or evidence"]
    if any(record.get(key, athlete) != athlete for record in (row, evidence)
           for key in ("athleteId", "stableId")):
        return "rejected", ["Athlete mismatch"]

    if category.startswith("quote_"):
        if not _source(evidence.get("url")):
            return "unresolved", ["Missing quote source"]
        if not all(evidence.get(k) for k in ("sourceId", "speaker", "text", "sha256", "occasion")):
            return "unresolved", ["Incomplete quote evidence"]
        if content != evidence.get("text"):
            return "rejected", ["Quote text changed"]
        for group, entries in quotes.items():
            for ref in entries:
                if all(ref.get(k) == evidence.get(k) and k in ref
                       for k in ("stableId", "sourceId", "url", "sha256", "start", "end")):
                    if ref["text"] != content:
                        return "rejected", ["Quote text changed"]
                    if category != "quote_" + group or any(
                            ref.get(k) != evidence.get(k) for k in ("speaker", "occasion", "spokenAt", "publishedAt")):
                        return "rejected", ["Quote attribution changed"]
                    if "transcriptionLead" not in ref["flags"]:
                        return "verified", []
        return "unresolved", ["Quote snapshot or span unavailable"]

    if category in ("story", "image"):
        source = evidence.get("source") or {}
        if not _source(source.get("url")) or not source.get("sourceId"):
            return "unresolved", ["Missing passage source"]
        ids = evidence.get("evidenceIds") or []
        passages = {lead["evidenceId"]: passage for lead, passage in
                    zip(dossier.get("leads", []), dossier.get("passages", []))}
        if not isinstance(ids, list) or not ids or any(key not in passages for key in ids):
            return "unresolved", ["Cited passage unavailable"]
        excerpt = evidence.get("excerpt")
        if not excerpt:
            return "unresolved", ["Missing passage text"]
        if any(set(ids).intersection(conflict["evidenceIds"])
               for conflict in dossier.get("unresolvedConflicts", [])):
            return "unresolved", ["Conflicting sources"]
        if any(lead.get("confidence") == "low" and lead["evidenceId"] in ids
               for lead in dossier["leads"]):
            return "unresolved", ["Low confidence source"]
        if not any(passages[key]["text"] == excerpt and all(
                passages[key].get(k) == source[k] for k in ("sourceId", "url")) for key in ids):
            return "rejected", ["Citation does not match passage"]
        checks = [_compare(content, excerpt, batch["athlete"])]
        if evidence.get("connection"):
            checks.append(_compare(evidence["connection"], excerpt, batch["athlete"]))
        for status in ("rejected", "unresolved"):
            reasons = [reason for state, issues in checks if state == status for reason in issues]
            if reasons:
                return status, list(dict.fromkeys(reasons))
        return "verified", []

    if category == "moment":
        refs = dossier.get("moments", [])
    elif category == "social":
        refs = [social] if social and "private" in social else []
    else:
        refs = [card for card in structured[0] if card["category"] == category
                and card.get("athleteId") == athlete]
    for ref in refs:
        expected, proof = option(category, ref)
        if not proof:
            continue
        if category in ("moment", "social"):
            if not _source(proof.get("source")) or proof["evidenceId"] != evidence.get("evidenceId"):
                continue
        elif not all(_source(s.get("url")) for s in proof["sources"].values()):
            continue
        if evidence != proof:
            return "rejected", ["Source or supporting data changed"]
        if content != expected:
            return "rejected", ["Draft differs from source projection"]
        return "verified", []
    return "unresolved", ["Source projection unavailable"]


def validate(batch, *, dossier=None, quotes=None, structured=None, social=None):
    """Return a new review batch. Preserve original drafts and editorial state."""
    result = deepcopy(batch)
    dossier = dossier or {}
    if dossier.get("stableId") != batch["stableId"]:
        dossier = {}
    rows = result["candidates"]
    result["candidates"] = []
    audit = result.setdefault("audit", [])
    gaps = {gap["category"]: gap for gap in result["gaps"]}
    for row in rows:
        status, reasons = _check(row, batch, dossier, quotes or {}, structured or ([], {}), social)
        row["validation"] = dict(status=status, reasons=reasons)
        if status == "verified":
            result["candidates"].append(row)
            continue
        audit.append(row)
        key = row["category"]
        if key not in gaps:
            gaps[key] = dict(category=key, missing=0, reason="validation", details=[])
            result["gaps"].append(gaps[key])
        gaps[key]["missing"] += 1
        gaps[key]["details"].extend(reasons)
    return result
