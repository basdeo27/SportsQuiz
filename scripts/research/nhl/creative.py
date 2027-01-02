"""Private five-athlete NHL pilot with independent local and paid response caches."""
import argparse
import csv
import fcntl
import hashlib
import json
import os
import re
from pathlib import Path

from ..common import normalize, spoiler
from ..nba import paid
from ..creative import Paragraphs, issues
from ..creative_review import page
from ..nba.refine import local_json
from ..sources import Sources, encode, write
from .collector import BASE, players

OUT = BASE / "creative"
MODEL = "qwen3:8b"
TOPICS = Path(__file__).with_name("topics.tsv")
ALIASES = {
    "nhl_001": ["The Great One", "Gretz"],
    "nhl_002": ["Sid", "Sid the Kid"],
    "nhl_003": ["Alex", "Ovi", "Ovie", "Great Eight", "Ovechkina"],
    "nhl_004": ["McJesus", "McDavo"],
    "nhl_005": ["Super Mario", "Le Magnifique"],
}
TASKS = {
    "story": "Write a 15 to 24 word English quiz clue per fact about an anonymous hockey player. "
             "Use he or his. Build around ONE distinctive detail. Paraphrase in fresh language. No questions. "
             "Keep roles, uncertainty, quantities and units exact. Never infer motives, achievements or causation.",
    "image": "Write a one-sentence visual riddle per fact for a photographer. Describe a physically plausible "
             "still life with two or three distinctive objects that indirectly suggest this fact. No people, "
             "portraits, words, lettering, captions, logos, generic hockey gear, brand names or explanations.",
}


def collect(offline):
    cache = Sources(BASE / "cache", offline=offline)
    with TOPICS.open(encoding="utf8") as f:
        topics = list(csv.reader(f, delimiter="\t"))
    subjects = {}
    for key, name, section in list(players())[:5]:
        dossier = json.loads((BASE / "first-20" / f"{key}.json").read_bytes())
        url = "https://en.wikipedia.org/wiki/" + name.replace(" ", "_")
        if url not in section or dossier["player"]["name"] != name:
            raise ValueError(f"Reference mismatch for {key}")
        parser = Paragraphs()
        parser.feed(cache.get(key, url, html=True))
        parser.close()
        if not all(normalize(part) in normalize(parser.rows[0]) for part in name.split()):
            raise ValueError("Article identity mismatch")
        facts = {}
        for player, anchor, summary in topics:
            if player != key:
                continue
            paragraph, = [p for p in parser.rows if anchor in p]
            if spoiler(summary, name, ALIASES[key]):
                raise ValueError(f"Answer in prompt for {key}: {anchor}")
            pos = paragraph.index(anchor)
            category = "story" if len(facts) < 5 else "image"
            item = category + str(len(facts) % 5 + 1)
            facts[item] = dict(category=category, summary=summary, source=cache.records[key],
                               excerpt=paragraph[max(0, pos-180):pos+250], anchor=anchor)
        if len(facts) != 10 or len({x["summary"] for x in facts.values()}) != 10:
            raise ValueError("Ten unique topics required")
        subjects[key] = dict(name=name, facts=facts, nhlId=dossier["player"]["nhlId"])
    if set(subjects) != set(ALIASES):
        raise ValueError("Unexpected pilot roster")
    return subjects


def jobs(subjects):
    for key, subject in subjects.items():
        for category, task in TASKS.items():
            entries = {i: f["summary"] for i, f in subject["facts"].items() if f["category"] == category}
            prompt = (task + " Never name or identify the athlete by initials or nickname. No inventions. "
                      "Return ONLY one JSON object with the same keys and one short string per key. "
                      "No markdown, commentary, or additional keys.\n" + json.dumps(entries, ensure_ascii=False))
            schema = dict(type="object", required=list(entries), additionalProperties=False,
                          properties={k: dict(type="string") for k in entries})
            digest = hashlib.sha256(encode([key, prompt, schema])).hexdigest()
            yield key, digest, prompt, schema


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--ollama", action="store_true")
    mode.add_argument("--cap-cents", type=int, choices=range(1, 26))
    mode.add_argument("--collect-only", action="store_true")
    parser.add_argument("--dossier", help="Review ranked dossier JSON, optionally filling gaps with --ollama")
    args = parser.parse_args()
    if args.dossier:
        if args.collect_only or args.cap_cents:
            parser.error("--dossier supports cached or local drafts only")
        from ..creative_drafts import run
        return run(args.dossier, "nhl", OUT, MODEL, args.ollama)
    subjects = collect(offline=not args.collect_only)
    write(OUT / "evidence.json", encode(subjects))
    batches = list(jobs(subjects))
    if args.collect_only:
        return
    if args.ollama:
        for key, digest, prompt, schema in batches:
            path = OUT / MODEL.replace(":", "-") / f"{digest}.json"
            if not path.exists():
                write(path, encode(local_json(MODEL, prompt, schema)))
            print(key, schema["required"][0], flush=True)
        return
    if args.cap_cents:
        with (OUT / "run.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            paid.run_prompts([(d, p) for _, d, p, _ in batches], OUT, args.cap_cents,
                             os.environ["ANTHROPIC_API_KEY"])
        return
    render(subjects, batches)


def assess(reply, item, fact, name, aliases, seen):
    values = reply["templates"]
    text = values.get(item) if isinstance(values, dict) else None
    flags = issues(text, dict(fact, excerpt=fact["summary"]), name, aliases, seen)
    if not isinstance(text, str):
        return dict(text="", flags=flags)
    if "Source wording overlap" in flags:
        flags.remove("Source wording overlap")
        flags.append("Prompt wording overlap")
    if "Source wording overlap" in issues(text, fact, name, aliases, []):
        flags.append("Source wording overlap")
    if fact["category"] == "image" and re.search(
            r"\b(?:placard|lettering|inscribed|label|emblem|number|written|etched|portrait|photograph|photo|text)\b",
            text, re.I) and "Check visual spoiler" not in flags:
        flags.append("Check visual spoiler")
    if re.search(r"\b(?:over|under|nearly|at least|more than|less than)\s*\$?\d", text, re.I):
        flags.append("Verify quantity qualifier")
    if fact["category"] == "story" and not 15 <= len(text.split()) <= 24:
        flags.append("Outside 15–24 words")
    return dict(text=text, flags=flags)


def render(subjects, batches):
    state = json.loads((OUT / "ledger.json").read_bytes())
    rows, usage, previous = [], {}, {}
    for key, digest, _, schema in batches:
        subject = subjects[key]
        local = json.loads((OUT / MODEL.replace(":", "-") / f"{digest}.json").read_bytes())
        remote = state["replies"].get(digest)
        if not remote or remote["model"] != paid.MODEL or local["model"] != MODEL:
            raise ValueError(f"Missing matched pair for {key}")
        usage[digest] = [{k: v for k, v in r.items() if k != "templates"} for r in (local, remote)]
        for item in schema["required"]:
            fact = subject["facts"][item]
            pair = [assess(r, item, fact, subject["name"], ALIASES[key], previous.setdefault((key, r["model"]), []))
                    for r in (local, remote)]
            rows.append(dict(id=f"{key}-{item}", request=digest, athlete=subject["name"], evidence=fact,
                             category=fact["category"], **pair[0], sonnet=pair[1],
                             status="flagged" if pair[0]["flags"] else "review"))
    result = dict(league="NHL", model=MODEL, paidModel=paid.MODEL, paidCost=state["spentMicros"]/1e6,
                  usage=usage, candidates=rows)
    write(OUT / "comparison.json", encode(result))
    write(OUT / "comparison.html", page(result).encode())
    for kind in TASKS:
        for model in ("local", "sonnet"):
            drafts = [r.get(model, r) for r in rows if r["category"] == kind]
            print(kind, model, sum(not r["flags"] for r in drafts), "unflagged of", len(drafts))


if __name__ == "__main__":
    main()
