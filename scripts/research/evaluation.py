"""Offline pilot review. Run python3 -B -m scripts.research.evaluation --root DIR.

Reads version 1 dossiers from DIR/dossiers. Optional --reviews JSON maps pilot
keys to evidence IDs to lists of relevant topic IDs (story1 through image5).
An empty list means reviewed and irrelevant. Omitted claims remain unjudged.
Coverage counts distinct supported topics among evaluated athletes only.
Duplicates count repeated ranked text after case and whitespace normalization. Confirmed coverage
is a lower bound while reviews are pending. Support checks traceability only.
"""
import argparse
import csv
import json
from pathlib import Path

from .dossier import DEFAULT_ROOT
from .nba.benchmark import IDS
from .sources import encode


PILOTS = {f"nba_{i:03}": "nba:" + IDS[f"nba_{i:03}"] for i in range(1, 6)}
PILOTS.update({f"nhl_{i:03}": "nhl:" + pid for i, pid in enumerate(
    ("8447400", "8471675", "8471214", "8478402", "8448782"), 1)})


def references():
    from .nba.creative import TOPICS

    rows = {key: [(anchor, None) for group in TOPICS[key] for anchor in group]
            for key in PILOTS if key.startswith("nba")}
    with Path(__file__).with_name("nhl").joinpath("topics.tsv").open(encoding="utf8") as file:
        for key, anchor, summary in csv.reader(file, delimiter="\t"):
            rows.setdefault(key, []).append((anchor, summary))
    labels = [f"{kind}{i}" for kind in ("story", "image") for i in range(1, 6)]
    return {key: {label: dict(anchor=anchor, summary=summary)
                  for label, (anchor, summary) in zip(labels, values, strict=True)}
            for key, values in rows.items()}


def normalized(text):
    return " ".join(text.casefold().split())


def score(dossier, topics, reviews):
    sources = {(s["sourceId"], s["sha256"], s["url"]) for s in dossier["sources"]}
    evidence = {}
    for passage in dossier["passages"]:
        source = passage["sourceId"], passage["sha256"], passage["url"]
        if source in sources and passage["url"] and passage["stableId"] == dossier["stableId"]:
            eid = (f'{passage["stableId"]}:{passage["sourceId"]}:{passage["sha256"]}:'
                   f'{passage["start"]}:{passage["end"]}')
            evidence[eid] = passage

    claims = []
    seen, overlap, confirmed = set(), set(), set()
    for fact in dossier["rankedFacts"]:
        eid = fact["evidenceId"]
        text = normalized(fact["text"])
        primary = evidence.get(eid)
        supported = bool(primary and text and primary["text"] == fact["text"]
                         and primary["sourceId"] == fact["sourceId"]
                         and fact["claimType"] != "unverified")
        hits = sorted(k for k, topic in topics.items() if normalized(topic["anchor"]) in text)
        relevant = reviews.get(eid)
        if eid in reviews and (not isinstance(relevant, list) or set(relevant) - topics.keys()):
            raise ValueError("Invalid relevance judgement")
        if supported:
            overlap.update(hits)
            confirmed.update(relevant or [])
        links = [dict(evidenceId=key, url=evidence[key]["url"])
                 for key in sorted({eid, *fact["evidenceIds"]}) if key in evidence]
        claims.append(dict(evidenceId=eid, text=fact["text"], evidence=links,
                           duplicate=text in seen, unsupported=not supported,
                           anchorMatches=hits, relevantTopics=relevant))
        seen.add(text)
    if reviews.keys() - {claim["evidenceId"] for claim in claims}:
        raise ValueError("Review refers to an unknown ranked fact")
    return dict(topics=topics, claims=claims, coveredTopics=sorted(confirmed),
                overlapTopics=sorted(overlap), topicCount=len(topics), claimCount=len(claims),
                confirmed=len(confirmed), overlap=len(overlap),
                reviewed=sum(c["relevantTopics"] is not None for c in claims),
                duplicates=sum(c["duplicate"] for c in claims),
                unsupported=sum(c["unsupported"] for c in claims))


def evaluate(root=DEFAULT_ROOT, reviews=None):
    reviews = reviews or {}
    if reviews.keys() - PILOTS.keys():
        raise ValueError("Unknown pilot")
    dossiers = {}
    missing = {}
    for key, stable_id in PILOTS.items():
        path = Path(root) / "dossiers" / f"{stable_id}.json"
        try:
            data = json.loads(path.read_bytes())
        except FileNotFoundError:
            missing[key] = f"Missing private fixture: {path.name}"
            continue
        if data["schemaVersion"] != 1 or data["stableId"] != stable_id:
            raise ValueError(f"Unexpected dossier for {key}")
        dossiers[key] = data

    answers = references()
    athletes = {key: dict(stableId=data["stableId"], gaps=data["gaps"],
                          **score(data, answers[key], reviews.get(key, {})))
                for key, data in dossiers.items()}
    totals = {field: sum(row[field] for row in athletes.values())
              for field in ("topicCount", "confirmed", "overlap", "claimCount",
                            "reviewed", "duplicates", "unsupported")}
    return dict(expected=len(PILOTS), evaluated=len(athletes), missing=missing,
                athletes=athletes, totals=totals)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    parser.add_argument("--reviews", type=Path)
    args = parser.parse_args()
    reviews = json.loads(args.reviews.read_bytes()) if args.reviews else None
    print(encode(evaluate(args.root, reviews)).decode(), end="")
