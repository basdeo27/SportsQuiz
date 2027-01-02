"""Deterministic offline selection for one athlete's snapshot."""

import re
from dataclasses import dataclass
from urllib.parse import urlsplit

from .classify import classify_passages


# Strip presentation and attribution so a caption and a post can match.
_IGNORE = set("""
a an the and of to at in on for by with from as his her their he she i my was is
are had has when during did made number said says recalled told explained
photo photos photograph picture image shows showing posted shared instagram social
media twitter tweeted wearing wore according reportedly
""".split())
_ALIASES = {
    "uniform": "jersey", "shirt": "jersey", "mom": "mother", "dad": "father",
    "debuted": "debut", "draft": "drafted", "selected": "drafted",
    "score": "scored", "winning": "won", "win": "won", "title": "championship", "titles": "championship",
    "child": "childhood", "points": "point", "goals": "goal",
}
_TOPICS = set("""
born childhood family parents mother father nickname inspired jersey tattoo helmet
debut drafted traded signed scored won championship olympics tournament finals
""".split())


@dataclass
class _Passage:
    lead: dict
    row: dict
    terms: set
    numbers: set
    topics: set
    eras: set
    specificity: int
    negated: bool

    @property
    def id(self):
        return self.lead["evidenceId"]

    @property
    def relevance(self):
        if self.lead["confidence"] == "low" or not self.lead["categories"]:
            return 0
        return 2 if self.lead["confidence"] == "high" else 1


def fact_terms(text):
    """Shared vocabulary for offline passage and draft comparisons."""
    normalized = re.sub(r"\bno\.\s*(?=\d)", "number ", text.casefold())
    normalized = re.sub(r"n['’]t\b", " not", normalized)
    words = re.findall(r"\w+", normalized.replace("grew up", "childhood"))
    negated = bool({"not", "never", "no"}.intersection(words))
    terms = {_ALIASES.get(w, w) for w in words if w not in _IGNORE and w not in {"not", "never", "no"}}
    numbers = {w for w in terms if w.isdigit()}
    topics = terms & _TOPICS
    return terms, numbers, topics, negated


def _describe(lead, row):
    text = row["text"]
    terms, numbers, topics, negated = fact_terms(text)
    eras = {f"{int(n) // 10 * 10}s" for n in numbers if re.fullmatch(r"(19|20)\d\d", n)}
    if "childhood" in topics:
        eras.add("childhood")
    # Snapshot passages start with the player's name. Require detail beyond it.
    tail = " ".join(text.split()[2:])
    names = {w.casefold() for w in re.findall(r"\b[A-Z]\w+", tail)} & terms
    details = len(numbers) + len(names)
    specific = min(4, details + len(topics)) if topics and (details or len(terms) >= 6) else 0
    return _Passage(lead, row, terms, numbers, topics, eras, specific, negated)


def _matches(a, b):
    if a.numbers != b.numbers:
        return False
    if a.terms == b.terms:
        return True
    return bool(a.topics & b.topics) and len(a.terms & b.terms) >= .75 * len(a.terms | b.terms)


def _corroboration(group):
    # Count additional reports only when both publisher and wording differ.
    hosts, hashes, wording = set(), set(), set()
    for item in group:
        if not item.relevance:
            continue
        host = (urlsplit(item.row["url"]).hostname or "").removeprefix("www.")
        digest = item.row["sha256"]
        words = tuple(re.findall(r"\w+", item.row["text"].casefold()))
        if host and host not in hosts and digest not in hashes and words not in wording:
            hosts.add(host)
            hashes.add(digest)
            wording.add(words)
    return max(0, len(hosts) - 1)


def rank_passages(snapshot, limit=5, local_model=None):
    """Return up to limit representative leads with all matching citation IDs.

    Only direct or reported representatives compete. Low-confidence copies
    remain traceable but cannot add support. Input and classifier stay unchanged.
    """
    return rank_classified(snapshot, classify_passages(snapshot, local_model), limit)


def rank_classified(snapshot, result, limit=5):
    """Rank an existing classification in snapshot order."""
    disputed = {eid for conflict in result["unresolvedConflicts"] for eid in conflict["evidenceIds"]}
    items = [_describe(lead, row) for lead, row in zip(result["leads"], snapshot["passages"])]
    items.sort(key=lambda p: (-bool(p.relevance and p.specificity), -p.relevance, -p.specificity, p.id))
    groups = []
    for item in items:
        for group in groups:
            if _matches(group[0], item):
                group.append(item)
                break
        else:
            groups.append([item])

    remaining = {}
    for group in groups:
        best = group[0]
        ids = sorted({p.id for p in group})
        if any(p.negated != best.negated for p in group):
            continue
        if best.relevance and best.specificity and disputed.isdisjoint(ids):
            remaining[best.id] = best, ids, _corroboration(group)

    selected, topics, eras = [], set(), set()
    while remaining and len(selected) < limit:
        scores = {}
        for key, (item, ids, support) in remaining.items():
            novelty = 3 * bool(item.topics - topics) + 2 * bool(item.eras - eras)
            scores[key] = item.specificity + item.relevance + min(2, support) + novelty
        key = min(scores, key=lambda k: (-scores[k], k))
        item, ids, support = remaining.pop(key)
        new_topics = sorted(item.topics - topics)
        new_eras = sorted(item.eras - eras)
        reason = (f"Specificity {item.specificity}, relevance {item.relevance}, "
                  f"additional reports {support}, new topics {', '.join(new_topics) or 'none'}, "
                  f"new eras {', '.join(new_eras) or 'none'}")
        selected.append(dict(item.lead, evidenceIds=ids, score=scores[key], selectionReason=reason))
        topics.update(item.topics)
        eras.update(item.eras)
    return selected
