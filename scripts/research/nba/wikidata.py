"""Resolve an exact ESPN NBA identity, retaining dated claims and qualifiers."""
import re
from urllib.parse import urlencode


def claims(entity, prop):
    for claim in entity["claims"].get(prop, []):
        if claim.get("rank") != "deprecated" and claim["mainsnak"]["snaktype"] == "value":
            yield claim, claim["mainsnak"]["datavalue"]["value"]


def values(claim, prop):
    return [snak["datavalue"]["value"] for snak in claim.get("qualifiers", {}).get(prop, [])
            if snak["snaktype"] == "value"]


def years(claim, prop):
    return sorted({int(v["time"][1:5]) for v in values(claim, prop)
                   if v["precision"] >= 9 and re.match(r"^\+\d{4}-", v["time"])})


def collect(sources, player_id, through):
    query = f'SELECT ?player WHERE {{ ?player wdt:P3685 "{player_id}" . }} LIMIT 2'
    lookup = sources.get("lookup", "https://query.wikidata.org/sparql?" + urlencode(dict(query=query, format="json")))
    matches = lookup["results"]["bindings"]
    if len(matches) != 1:
        raise ValueError("No unique Wikidata match for ESPN ID")
    qid = matches[0]["player"]["value"].split("/")[-1]
    if not re.fullmatch(r"Q[1-9]\d*", qid):
        raise ValueError("Invalid Wikidata entity ID")
    url = f"https://www.wikidata.org/wiki/Special:EntityData/{qid}.json"
    entity = sources.get("entity", url)["entities"][qid]
    if {v for _, v in claims(entity, "P3685")} != {player_id}:
        raise ValueError("Wikidata ESPN identity conflict")
    teams, awards, numbers = [], [], []
    for claim, team in claims(entity, "P54"):
        starts, ends = years(claim, "P580"), years(claim, "P582")
        if starts and min(starts) > through:
            continue
        teams.append(dict(id=team["id"], startYears=starts, endYears=[e for e in ends if e <= through],
                          numbers=values(claim, "P1618"), statement=claim["id"], source="entity"))
    included = {t["id"] for t in teams}
    future = {team["id"] for _, team in claims(entity, "P54")} - included
    for claim, number in claims(entity, "P1618"):
        team_ids = [v["id"] for v in values(claim, "P54")]
        if team_ids and all(t in future for t in team_ids):
            continue
        numbers.append(dict(number=number, teamIds=[t for t in team_ids if t not in future],
                            statement=claim["id"], source="entity"))
    for claim, award in claims(entity, "P166"):
        dates = years(claim, "P585")
        if dates and min(dates) > through:
            continue
        awards.append(dict(id=award["id"], years=[y for y in dates if y <= through],
                           statement=claim["id"], source="entity"))
    ids = sorted({r["id"] for r in teams + awards} | {t for n in numbers for t in n["teamIds"]})
    labels = {}
    for i in range(0, len(ids), 50):
        chunk = ids[i:i+50]
        params = dict(action="wbgetentities", ids="|".join(chunk), props="labels", languages="en", format="json")
        key = f"labels{i//50}"
        entities = sources.get(key, "https://www.wikidata.org/w/api.php?" + urlencode(params))["entities"]
        for item in chunk:
            labels[item] = dict(name=entities.get(item, {}).get("labels", {}).get("en", {}).get("value"), source=key)
    return dict(id=qid, labels=labels, memberships=sorted(teams, key=lambda t: t["startYears"] or [9999]),
                awards=awards, jerseyStatements=numbers, status="unverified_claims")
