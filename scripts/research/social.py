"""Offline social clue selection from a classified athlete dossier."""
import re
from datetime import date
from urllib.parse import urlsplit

from .common import spoiler


# Only original artwork directions can cross the public boundary. Keep the
# broader matching patterns for image briefs separate from source requirements.
_MOTIFS = {
    "sleep": (r"night[ -]night|sleep(?:ing)? (?:pose|gesture|celebration)",
              r"sleep\w*|night[ -]night|pillow\w*|nap\w*",
              "Sketch two folded mittens tucked beneath a crescent moon on a tiny pillow."),
    "heart": (r"heart hands|heart (?:shape )?with (?:his|her|their) hands",
              r"hearts?|finger heart",
              "Cut two paper hands from contrasting colors so the space between them forms a heart."),
    "archer": (r"archer (?:pose|gesture|celebration)|bow and arrow",
               r"archer\w*|bows?|arrows?",
               "Draw a bent twig strung with thread launching a single feather."),
}


def _overlaps(image, evidence, motif, pattern):
    if evidence == image.get("evidenceId") or evidence in image.get("evidenceIds", []):
        return True
    return any(re.search(rf"\b(?:{motif}|{pattern})\b", image.get(key, ""), re.I)
               for key in ("connection", "concept", "text", "brief"))


def social_brief(dossier, reviews, image_briefs=()):
    """Pick the first supported review in editorial order. Publish only brief.

    Supply evidenceId and exact platform, ISO date and attribution from the
    passage. Image briefs must belong to the same athlete.
    """
    rows = {lead["evidenceId"]: row
            for lead, row in zip(dossier["leads"], dossier["passages"])
            if lead.get("claimType") in ("direct", "reported")
            and lead.get("confidence") != "low"
            and lead.get("sourceId") == row.get("sourceId")}
    identity = dossier["identity"]
    gap = "No documented social clue"
    for review in reviews:
        evidence = review.get("evidenceId")
        row = rows.get(evidence)
        if not evidence or not row:
            continue
        source = row.get("url")
        try:
            url = urlsplit(source or "")
            if url.scheme not in ("https", "http") or not url.hostname:
                continue
            if date.fromisoformat(review.get("date")).isoformat() != review["date"]:
                continue
        except (TypeError, ValueError):
            continue
        details = {key: review.get(key) for key in ("platform", "date", "attribution")}
        if not all(isinstance(v, str) and v.strip() for v in details.values()):
            continue
        text = next((sentence for sentence in re.split(r"(?<=[.!?])\s+", row["text"])
                     if all(re.search(rf"(?<!\w){re.escape(v)}(?!\w)", sentence)
                            for v in details.values())), "")
        if re.search(r"\b(no|never|not|denied|fake|rumou?red)\b|n['’]t\b", text, re.I):
            continue
        if not re.search(r"\b(posted|posts?|tweeted|shared|trend|celebration)\b", text, re.I):
            continue
        text = re.sub(r"[@#]\S+", "", text)
        names = [identity["canonical_name"], *identity["aliases"]]
        if not any(name and re.search(rf"(?<!\w){re.escape(name)}(?!\w)", text, re.I)
                   for name in names):
            continue
        for motif, (documented, pattern, brief) in _MOTIFS.items():
            if not re.search(rf"\b(?:{documented})\b", text, re.I):
                continue
            if any(_overlaps(image, evidence, motif, pattern) for image in image_briefs):
                gap = "Social connection already used by an image brief"
                continue
            if spoiler(brief, identity["canonical_name"], identity["aliases"]):
                continue
            return dict(brief=brief, private=dict(details, source=source, evidenceId=evidence,
                                                  connection=motif))
    return dict(gap=gap)
