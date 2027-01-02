"""Private fixture report on stdout: python3 -B -m scripts.research.blind_benchmark

Synthetic pages exercise discovery and evidence tracing, not historical truth.
Keep redirected reports outside the repository. No provider or persistent cache.
"""
import io
import re
import tempfile
from time import perf_counter
from unittest.mock import patch

from .common import normalize
from .dossier import build_dossier
from .evaluation import PILOTS, normalized, score
from .nba import benchmark, espn
from .nhl import collector
from .sources import encode


# Cohort labels are for review only.
COHORT = (
    ("nba:592", "Steve Nash", "retired"),
    ("nba:4065648", "Jayson Tatum", "forward"),
    ("nhl:8471679", "Carey Price", "goalie"),
    ("nhl:8479318", "Auston Matthews", "center"),
)


def select(cohort=COHORT):
    excluded = set(PILOTS.values()) | {"nba:" + pid for pid in benchmark.IDS.values()}
    names = {"alexovechkin"}
    for reference in (benchmark.REFERENCE, collector.REFERENCE):
        headers = re.findall(r"^## \d+\. (.+?) — `(?:nba|nhl)_\d+`",
                             reference.read_text(encoding="utf8"), re.M)
        if len(headers) != 20:
            raise ValueError("Incomplete exclusion list")
        names.update(map(normalize, headers))
    for stable_id, name, _ in cohort:
        if stable_id in excluded or normalize(name) in names:
            raise ValueError("Curated or duplicate identity")
        excluded.add(stable_id)
        names.add(normalize(name))
    return cohort


def fixture_transport(stable_id, name):
    league, pid = stable_id.split(":")
    prop = "P3685" if league == "nba" else "P739"
    bio = "https://en.wikipedia.org/wiki/" + name.replace(" ", "_")
    entity = dict(claims={prop: [dict(mainsnak=dict(snaktype="value",
                                                    datavalue=dict(value=pid)))]},
                  sitelinks=dict(enwiki=dict(url=bio)))
    first, last = name.split(" ", 1)

    def fetch(request, timeout):
        url = request.full_url
        if url.endswith("/robots.txt"):
            return io.BytesIO()
        if url.endswith("/landing"):
            data = dict(playerId=pid, firstName=dict(default=first), lastName=dict(default=last))
        elif "query.wikidata.org" in url:
            data = dict(results=dict(bindings=[dict(player=dict(value="Q41"))]))
        elif url.endswith("/Q41.json"):
            data = dict(entities=dict(Q41=entity))
        elif url == bio or url == "https://www.nhl.com/player/" + pid:
            # Intentional syndication and one empty profile exercise gap handling.
            if stable_id == "nhl:8479318" and url != bio:
                return io.BytesIO(b"<p>No profile available.</p>")
            return io.BytesIO(f"<p>{name} won the fixture tournament in 2019.</p>".encode())
        elif league == "nba" and url == espn.BASE + pid:
            data = dict(athlete=dict(id=pid, displayName=name))
        else:
            raise AssertionError("Unexpected fixture request")
        return io.BytesIO(encode(data))

    return fetch


def review(dossier):
    result = score(dossier, {}, {})
    count = result["claimCount"]
    supported = count - result["unsupported"]
    gaps = list(dossier["gaps"])
    if not count:
        gaps.append("No ranked evidence")
    if result["unsupported"]:
        gaps.append("Unsupported ranked evidence")
    passages = [normalized(p["text"]) for p in dossier["passages"]]
    return dict(repeatedPassages=len(passages) - len(set(passages)),
                sourceTypes=sorted({s["sourceType"] for s in dossier["sources"]}),
                collected=len(dossier["sources"]), failed=len(dossier["failures"]),
                claims=count, supported=supported, duplicates=result["duplicates"],
                traceability=supported / count if count else None,
                evidence=result["claims"], gaps=gaps)


def run():
    athletes = {}
    for stable_id, name, label in select():
        league = stable_id.split(":")[0]
        with tempfile.TemporaryDirectory() as root, patch("scripts.research.sources.time.sleep"):
            start = perf_counter()
            dossier = build_dossier(league, name, stable_id, root=root,
                                    transport=fixture_transport(stable_id, name))
            elapsed = perf_counter() - start
        athletes[stable_id] = dict(name=name, cohort=label, seconds=elapsed,
                                   providerCalls=0, costUsd=0, **review(dossier))
    totals = {key: sum(row[key] for row in athletes.values())
              for key in ("repeatedPassages", "collected", "failed", "claims", "supported", "duplicates",
                          "seconds", "providerCalls", "costUsd")}
    return dict(mode="synthetic offline fixtures", athletes=athletes, totals=totals,
                recommendation="revise", approved=False,
                rationale="Synthetic traceability cannot establish real-world accuracy or coverage.",
                requiredReview="Verify provider identities, collect real profiles and independent "
                               "references, then manually check facts, duplicates and relevance.")


if __name__ == "__main__":
    print(encode(run()).decode(), end="")
