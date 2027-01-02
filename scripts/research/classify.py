"""Offline passage classification for the result of snapshots.collect."""
import json
import re


_RULES = {
    "story": r"grew up|childhood|family|parents?|mother|father|inspired|nickname|born|as a child|remembered",
    "visual": r"photos?|photographs?|pictures?|images?|jersey|uniform|tattoos?|wore|wearing|helmet|portrait",
    "quote": r"said|says|told|recalled|quoted|explained",
    "event": r"debut(?:ed)?|won|scored|drafted|traded|signed|championship|finals|olympics|tournament|game",
    "social": r"social media|posted|tweets?|tweeted|instagram|twitter|tiktok|facebook|reddit",
}
_UNCERTAIN = re.compile(
    r"\b(may|might|could|possibly|perhaps|rumou?rs?|rumou?red|allegedly|speculation|"
    r"unconfirmed|unverified|disputed|unclear|fans? claim(?:ed|s)?)\b|\?", re.I)
_DIRECT = re.compile(r'(?:\b(?:said|says|recalled|explained)\b[,]?|:)\s*["“][^"”]+["”]', re.I)
_CONFLICT = re.compile(r"\b(conflicting|contradictory|disputed|accounts differ|reports disagree)\b", re.I)
_BIRTH = re.compile(r"\bwas born (?:on |in )?[^.!?;\d]{0,20}(?:\d{1,2},? )?(\d{4})\b", re.I)


def _assessment(text, source):
    if _UNCERTAIN.search(text) or _CONFLICT.search(text) or source in ("social", "unknown"):
        return "unverified", "low", "Uncertain wording, disputed account or unverified source"
    if re.search(r"\b(reportedly|according to|reports? say|was quoted)\b", text, re.I):
        return "reported", "medium", "Wording attributes the statement to a secondary report"
    if _DIRECT.search(text) and source in ("interview", "profile"):
        return "direct", "high", "Attributed quotation in an interview or profile"
    return "reported", "medium", "Source reports the claim without confirmed first-hand attribution"


def _suggest(local_model, evidence_id, text):
    """A local adapter returns JSON for one passage. Only labels may be added."""
    if local_model is None:
        return set()
    try:
        reply = local_model(dict(evidenceId=evidence_id, text=text, categories=list(_RULES)))
        data = json.loads(reply)
    except (OSError, RuntimeError, ValueError, TypeError, ImportError, RecursionError):
        return set()
    if not isinstance(data, dict) or set(data) != {"evidenceId", "categories"}:
        return set()
    labels = data["categories"]
    if (data["evidenceId"] != evidence_id or not isinstance(labels, list)
            or any(not isinstance(label, str) or label not in _RULES for label in labels)):
        return set()
    return set(labels)


def classify_passages(snapshot, local_model=None):
    """Classify one player's snapshot. Neighbours and model text are never evidence."""
    sources = {(s["sourceId"], s["sha256"], s["url"]): s["sourceType"]
               for s in snapshot["sources"]}
    leads = []
    births = {}
    conflicts = []
    for row in snapshot["passages"]:
        key = row["sourceId"], row["sha256"], row["url"]
        if row["stableId"] != snapshot["stableId"] or key not in sources:
            raise ValueError("Passage does not match snapshot")
        source = sources[key]
        text = row["text"]
        evidence_id = (f'{row["stableId"]}:{row["sourceId"]}:{row["sha256"]}:'
                       f'{row["start"]}:{row["end"]}')
        labels = {name for name, pattern in _RULES.items()
                  if re.search(rf"\b(?:{pattern})\b", text, re.I)}
        if re.search(r'["“][^"”]+["”]', text):
            labels.add("quote")
        if source == "social":
            labels.add("social")
        labels.update(_suggest(local_model, evidence_id, text))
        kind, confidence, reason = _assessment(text, source)
        leads.append(dict(evidenceId=evidence_id, sourceId=row["sourceId"], sourceType=source,
                          categories=sorted(labels), claimType=kind, confidence=confidence,
                          rationale=f"{source} — {reason}"))
        if _CONFLICT.search(text):
            conflicts.append(dict(reason="Source signals disagreement", evidenceIds=[evidence_id]))
        for year in _BIRTH.findall(text):
            births.setdefault(year, set()).add(evidence_id)
    if len(births) > 1:
        ids = set().union(*births.values())
        conflicts.append(dict(reason="Different birth years reported", evidenceIds=sorted(ids)))
        for lead in leads:
            if lead["evidenceId"] in ids:
                lead.update(confidence="low", rationale="Birth years disagree across the evidence")
    return dict(leads=leads, unresolvedConflicts=conflicts)
