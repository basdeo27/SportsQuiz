"""Rank public links from a resolved player and an optional offline Wikidata entity."""
import re
from dataclasses import dataclass
from urllib.parse import parse_qsl, unquote, urlencode, urlsplit, urlunsplit

from .common import normalize
from .identity import PlayerIdentity
from .nba.wikidata import claims

# Exact publisher hosts keep discovery offline and exclude private hostnames and IPs.
PUBLISHERS = {"nba.com", "nhl.com", "espn.com", "sportsnet.ca", "tsn.ca",
              "cbc.ca", "si.com", "apnews.com", "reuters.com", "theguardian.com",
              "nytimes.com", "espn.go.com"}
PRIORITY = ("profile", "biography", "interview", "news")


@dataclass(frozen=True)
class Candidate:
    url: str
    reason: str
    stable_id: str
    source_type: str


@dataclass(frozen=True)
class Discovery:
    candidates: tuple[Candidate, ...]
    gaps: tuple[str, ...]


def _public_url(raw, biography=False):
    if not isinstance(raw, str) or re.search(r'[\\\x00-\x20\x7f]', raw):
        return None
    try:
        parts = urlsplit(raw)
    except ValueError:
        return None
    host = parts.netloc.lower()
    if parts.scheme not in ("http", "https"):
        return None
    host = host.removesuffix(":443" if parts.scheme == "https" else ":80")
    path = parts.path.rstrip("/")
    if not path or not path.startswith("/") or path.startswith("//"):
        return None
    if biography:
        if host != "en.wikipedia.org" or not path.startswith("/wiki/"):
            return None
    elif host.removeprefix("www.") not in PUBLISHERS:
        return None
    query = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True)
             if not k.lower().startswith("utm_") and k.lower() not in ("fbclid", "gclid")]
    return urlunsplit(("https", host, path, urlencode(sorted(query)), ""))


def _mentions(player, text):
    words = " ".join(normalize(w) for w in re.findall(r"\w+", text.replace("_", " ")))
    for name in (player.canonical_name, *player.aliases):
        tokens = [normalize(w) for w in re.findall(r"\w+", name)]
        if len(tokens) >= 2 and len(tokens[0]) > 1 and f" {' '.join(tokens)} " in f" {words} ":
            return True
    return False


def _references(entity, player):
    for statements in entity["claims"].values():
        for statement in statements:
            if statement.get("rank") == "deprecated":
                continue
            for reference in statement.get("references", []):
                snaks = reference.get("snaks", {})
                titles = [s.get("datavalue", {}).get("value", {}).get("text", "")
                          for s in snaks.get("P1476", [])]
                for snak in snaks.get("P854", []):
                    url = _public_url(snak.get("datavalue", {}).get("value"))
                    if not url:
                        continue
                    path = unquote(urlsplit(url).path)
                    if not any(_mentions(player, t) for t in (titles or [path])):
                        continue
                    interview = re.search(r"\b(interview|q&a)\b", " ".join(titles + [path]), re.I)
                    yield Candidate(url, "Full name in linked Wikidata reference",
                                    player.stable_id, "interview" if interview else "news")


def discover_sources(player: PlayerIdentity, entity=None) -> Discovery:
    """Use only direct ID links. An ESPN ID cannot identify an NBA.com profile."""
    nba = player.league == "nba"
    pid = player.source_ids["espn" if nba else "nhl"]
    prop = "P3685" if nba else "P739"
    links = []
    if not nba:
        links.append(Candidate(f"https://www.nhl.com/player/{pid}", "Resolved NHL ID",
                               player.stable_id, "profile"))
    if entity and entity.get("claims") and {str(v) for _, v in claims(entity, prop)} == {pid}:
        if nba:
            ids = {str(v) for _, v in claims(entity, "P3647")}
            number = ids.pop() if len(ids) == 1 else ""
            if re.fullmatch("[1-9][0-9]*", number):
                links.append(Candidate(f"https://www.nba.com/player/{number}",
                                       "NBA ID linked by ESPN ID", player.stable_id, "profile"))
        bio = _public_url(entity.get("sitelinks", {}).get("enwiki", {}).get("url"), True)
        if bio and _mentions(player, unquote(urlsplit(bio).path)):
            links.append(Candidate(bio, "English biography linked by provider ID",
                                   player.stable_id, "biography"))
        links.extend(_references(entity, player))

    unique = {}
    for link in sorted(links, key=lambda c: (PRIORITY.index(c.source_type), c.url)):
        unique.setdefault(link.url, link)
    found = {c.source_type for c in unique.values()}
    gaps = [kind for kind in PRIORITY[:2] if kind not in found]
    if not found.intersection(("interview", "news")):
        gaps.append("references")
    return Discovery(tuple(unique.values()), tuple(gaps))
