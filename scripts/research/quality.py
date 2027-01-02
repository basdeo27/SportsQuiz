"""Advisory checks for a single athlete's private review. Never edit drafts."""
import re
import unicodedata
from itertools import combinations

from .common import normalize
from .ranking import fact_terms


def _visible(content):
    if isinstance(content, dict):
        for key, value in content.items():
            if key not in {"type", "kind", "evidence", "private", "connection", "sources"}:
                yield from _visible(value)
    elif isinstance(content, list):
        for value in content:
            yield from _visible(value)
    elif content is not None:
        yield str(content)


def _fold(text):
    return "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))


def _reveals(text, name, aliases):
    words = re.findall(r"[^\W_]+", _fold(re.sub(r"['’]s\b", "", text)))
    parts = [normalize(w) for w in name.split() if normalize(w) not in {"jr", "sr", "ii", "iii", "iv", ""}]
    blocked = {p for p in parts if len(p) > 1} | {normalize(name)}
    blocked.update(normalize(a) for a in aliases if a)
    initials = "".join(p[0] for p in parts)
    # Preserve word boundaries while allowing punctuation inside names and aliases.
    limit = max(map(len, blocked))
    for i in range(len(words)):
        token = ""
        for word in words[i:]:
            token += word
            if len(token) > limit:
                break
            if token.casefold() in blocked or (len(initials) > 1 and token.rstrip("0123456789") == initials.upper()):
                return True
    return False


_PRAISE = re.compile(
    r"\b(one of the (?:very )?(?:best|greatest)|(?:true |living )?legend(?:ary)?|"
    r"unstoppable|incredible talent|amazing player|talented athlete|greatest of all time|exceptional (?:talent|skill)|great player|"
    r"world[ -]class|hard work and dedication|fan favo[u]?rite|inspired (?:millions|generations)|"
    r"heart of a champion|dominant force|remarkable career|all[ -]time great)\b", re.I)
_LABEL = re.compile(
    r"\b(?:nameplate|name tag|nametag|username|watermark|signature|autograph|"
    r"player(?:'s)? name|surname|full name|team logo|visible logo|named after (?:him|her|the player))\b", re.I)
_DIRECTIONS = set("draw depict illustrate recreate sketch render show create painting illustration poster "
                  "scene celebration celebrating celebrates after before player athlete this that it".split())


def _fact(text):
    text = re.sub(r"\b(?:changed|changes|switched|switches|traded in)\b", "switch", text, flags=re.I)
    text = re.sub(r"\b(?:clinched|captured|lifted)\b", "won", text, flags=re.I)
    terms, numbers, topics, negative = fact_terms(_fold(text))
    if "championship" in topics and "won" in topics:
        terms.remove("won")
        topics.remove("won")
    terms -= _DIRECTIONS
    # A switch from 8 to 24 is different from the reverse switch.
    sequence = re.findall(r"\d+", text) if "switch" in terms else []
    return terms, numbers, topics, negative, sequence


def _repeat(left, right):
    a, nums, topics, neg, order = left
    b, other, themes, opposite, sequence = right
    if neg != opposite or nums != other or (order and sequence and order != sequence):
        return False
    shared = a & b
    if not shared:
        return False
    if a == b:
        return True
    # Require a common event and matching details beyond its general topic.
    return (bool(topics & themes) and topics == themes and len(shared) >= 3
            and (a <= b or b <= a or len(shared) >= .8 * len(a | b)))


def assess_quality(batch, identity=None):
    """Return findings keyed by draft ID. Pass dossier identity for alias coverage."""
    identity = identity or batch.get("identity", {})
    if identity.get("stable_id", batch.get("stableId")) != batch.get("stableId"):
        raise ValueError("Review identity mismatch")
    aliases = identity.get("aliases", batch.get("aliases"))
    reports, facts = {}, {}
    for row in batch["candidates"]:
        uid = row["id"]
        text = " ".join(_visible(row["content"]))
        flags = []
        if _reveals(text, batch["athlete"], aliases or ()):
            flags.append("Possible spoiler from name, alias or initials")
        if "@" in text or re.search(r"https?://|www\.", text, re.I):
            flags.append("Possible spoiler from handle or link")
        if _LABEL.search(text):
            flags.append("Check revealing label or branding")
        if _PRAISE.search(text):
            flags.append("Generic praise")
        facts[uid] = _fact(text)
        _, numbers, topics, _, _ = facts[uid]
        if flags:
            reason = "Resolve flagged wording before judging difficulty."
        elif numbers or topics:
            cues = sorted(numbers | topics)
            reason = "Recognition may be easier from " + ", ".join(cues) + "."
        else:
            reason = "No explicit number or familiar event detected. Check whether the clue is too indirect."
        reports[uid] = dict(flags=flags, provisionalDifficulty=row["difficulty"],
                            difficultyReason=reason, repeatedWith=[], aliasesChecked=aliases is not None)
    for a, b in combinations(facts, 2):
        if _repeat(facts[a], facts[b]):
            for uid, other in ((a, b), (b, a)):
                report = reports[uid]
                if not report["repeatedWith"]:
                    report["flags"].append("Possible repeated fact")
                report["repeatedWith"].append(other)
    return reports
