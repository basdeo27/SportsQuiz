"""League-independent identity and player-facing text checks."""
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def normalize(name):
    return "".join(c for c in unicodedata.normalize("NFKD", name.casefold()) if c.isalnum())


def spoiler(text, name, aliases=()):
    parts = [normalize(w) for w in name.split() if w.lower().strip(".") not in {"jr", "sr", "ii", "iii"}]
    blocked = {w for w in parts if len(w) > 1} | {normalize(name)}
    blocked.update(normalize(a) for a in aliases if a)
    if len(parts) > 1:
        blocked.add("".join(p[0] for p in parts if p))
    tokens = [normalize(w) for w in text.split() if normalize(w)]
    return "@" in text or any("".join(tokens[i:j]) in blocked
                              for i in range(len(tokens)) for j in range(i+1, min(len(tokens), i+4)+1))


def timeline(rows):
    """Group adjacent played seasons, leaving return spells and gaps separate."""
    spells = []
    for row in rows:
        if not row["games"] or not row["team"] or row["team"] in ("Total", "Totals"):
            continue
        if spells and spells[-1]["team"] == row["team"] and spells[-1]["lastEndYear"] + 1 == row["endYear"]:
            spells[-1]["lastEndYear"] = row["endYear"]
        else:
            spells.append(dict(team=row["team"], firstEndYear=row["endYear"],
                               lastEndYear=row["endYear"], source="seasons"))
    return spells


def season_label(end):
    return f"{end-1}–{end%100:02d}"


def span(t):
    first, last = t["firstEndYear"], t["lastEndYear"]
    return season_label(first) if first == last else f"{season_label(first)} to {season_label(last)}"
