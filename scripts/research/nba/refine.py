"""Offline NBA editorial comparison. Only explicit --ollama contacts loopback."""
import argparse
import hashlib
import json
import re
from pathlib import Path
from urllib.request import Request, build_opener, ProxyHandler, HTTPRedirectHandler

from .collector import ROOT, ROSTER
from .hints import spoiler
from ..sources import encode, write

INSTRUCTIONS = """Edit NBA quiz clues. Return one JSON object mapping each id to a short English template.
Use every bracketed fact key for that clue exactly once, e.g. "Who wore [C] for [B] in the [A]?"
The keys will be replaced verbatim. Keep timeline order. Vary openings and rhythm.
Use only connecting prose. No new claims, numbers, names, nicknames, answers, links or markdown."""


def facts(row):
    text = row["text"].rstrip(".")
    if row["category"] == "timeline":
        parts = text.split(": ", 1)
    else:
        parts = text.replace(". Per game: ", " · Per game: ").replace(". ", " · ", 1).split(" · ")
    return {f"[{chr(65+i)}]": part for i, part in enumerate(parts)}


def packet(rows):
    clues = {str(r["index"]): dict(category=r["category"], facts=facts(r)) for r in rows}
    prompt = INSTRUCTIONS + "\n" + json.dumps(clues, ensure_ascii=False)
    return dict(key=hashlib.sha256(prompt.encode()).hexdigest(), prompt=prompt)


def render(row, template, name, aliases):
    if not isinstance(template, str) or len(template) > 400:
        raise ValueError("Missing or malformed template")
    values = facts(row)
    slots = re.findall(r"\[[A-Z]\]", template)
    if sorted(slots) != sorted(values):
        raise ValueError("Missing, duplicate or unknown fact")
    if row["category"] == "timeline" and slots != list(values):
        raise ValueError("Timeline order changed")
    prose = re.sub(r"\[[A-Z]\]", "", template)
    if re.search(r"[^a-zA-Z ’'.,?!:—–-]|www\.|https?", prose, re.I):
        raise ValueError("Unexpected template content")
    text = re.sub(r"\[[A-Z]\]", lambda m: values[m[0]], template).strip()
    if spoiler(text, name, aliases) or len(text.encode()) > 400:
        raise ValueError("Possible spoiler or oversized clue")
    if text == row["text"]:
        raise ValueError("Unchanged")
    return text


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def local(model, prompt):
    return local_json(model, *structured_prompt(prompt))


def local_json(model, content, schema, limit=800):
    if not re.fullmatch(r"[\w.:-]+", model) or "cloud" in model.lower():
        raise ValueError("Choose an installed local model")
    client = build_opener(ProxyHandler({}), NoRedirect())
    base = "http://127.0.0.1:11434/api/"
    with client.open(base + "tags", timeout=5) as response:
        models = json.load(response)["models"]
    if not any(m["name"] == model and not m.get("remote_host") and m.get("size", 0) > 1000000 for m in models):
        raise ValueError("Installed local model required, including tag")
    payload = dict(model=model, prompt=content, stream=False, format=schema, think=False,
                   options=dict(temperature=0, num_predict=limit))
    request = Request(base + "generate", encode(payload), {"Content-Type": "application/json"})
    with client.open(request, timeout=180) as response:
        result = json.load(response)
    return dict(templates=json.loads(result["response"]), model=model,
                inputTokens=result.get("prompt_eval_count"), outputTokens=result.get("eval_count"),
                apiCostUsd=0)


def structured_prompt(prompt):
    instructions, raw = prompt.rsplit("\n", 1)
    clues = json.loads(raw)
    fields = {key: {"type": "string"} for key in clues}
    schema = dict(type="object", properties=fields, required=list(fields), additionalProperties=False)
    lines = [instructions, "Example output for a season and a timeline:",
             '{"100":"Whose averages are these? [B], [A] — [C]. [D], [E], [F].",'
             '"101":"Whose career is this? [A]: [B]."}',
             "Use the exact bracket labels listed for each ID. Never copy their values."]
    for key, clue in clues.items():
        labels = " | ".join(f"{k}={v}" for k, v in clue["facts"].items())
        lines.append(f'ID {key} ({clue["category"]}): {labels}')
    return "\n".join(lines), schema


def compare(batch, replies, roster):
    results, usage = [], {}
    for subject in batch["subjects"]:
        pid = subject["id"]
        rows = [r for r in batch["candidates"] if r["athleteId"] == pid]
        if not rows:
            continue
        key = packet(rows)["key"]
        reply = replies.get(key, {})
        templates = reply.get("templates", {})
        if reply:
            usage[key] = {k: reply.get(k) for k in ("model", "inputTokens", "outputTokens", "apiCostUsd")}
        for row in rows:
            item = dict(original=row, requestKey=key, status="pending")
            if reply:
                try:
                    template = templates.get(str(row["index"])) if isinstance(templates, dict) else None
                    text = render(row, template, subject["name"], roster.get(pid, []))
                    item.update(status="review", text=text)
                except ValueError as error:
                    item.update(status="rejected", reason=str(error))
            results.append(item)
    return dict(results=results, usage=usage, subjects=batch["subjects"], sharedSources=batch["sharedSources"])


def report(comparison):
    rows = comparison["results"]
    names = {s["id"]: s["name"] for s in comparison["subjects"]}
    counts = [f'{sum(r["status"] == state for r in rows)} {state}' for state in ("review", "rejected", "pending")]
    lines = ["# NBA editorial comparison", "", " · ".join(counts), "",
             "Verify wording and meaning before approval. Original evidence is in comparison.json."]
    previous = None
    for item in rows:
        row = item["original"]
        if previous != row["athleteId"]:
            previous = row["athleteId"]
            lines.extend(["", "## " + names[previous]])
        lines.extend(["", "### " + row["category"].replace("_", " ").title(), "", row["text"], "",
                      "> " + item.get("text", item.get("reason", "Pending"))])
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=ROOT / ".research/nba")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--ollama")
    mode.add_argument("--responses", type=Path)
    args = parser.parse_args()
    batch = json.loads((args.directory / "deterministic/drafts.json").read_bytes())
    roster = {p["id"]: p["answers"] for p in json.loads(ROSTER.read_bytes())}
    packets = [packet(rows) for s in batch["subjects"]
               if (rows := [r for r in batch["candidates"] if r["athleteId"] == s["id"]])]
    root = args.directory / "refined"
    write(root / "requests.json", encode(packets))
    if not args.ollama and not args.responses:
        print(f"Prepared {len(packets)} prompts in {root / 'requests.json'}")
        return
    out = root / ("imported" if args.responses else "ollama-v2-" + hashlib.sha256(args.ollama.encode()).hexdigest()[:12])
    cache = out / "responses.json"
    replies = json.loads(args.responses.read_bytes()) if args.responses else (
        json.loads(cache.read_bytes()) if cache.exists() else {})
    if not isinstance(replies, dict) or any(not isinstance(r, dict) for r in replies.values()):
        parser.error("Expected a JSON object of request keys and response objects")
    if args.ollama:
        for request in packets:
            key = request["key"]
            if key not in replies:
                try:
                    replies[key] = local(args.ollama, request["prompt"])
                except (ValueError, OSError, KeyError, TypeError) as error:
                    print(f"Stopped at {key[:10]} ({error}). Completed responses retained.")
                    break
                write(cache, encode(replies))
    comparison = compare(batch, replies, roster)
    write(out / "comparison.json", encode(comparison))
    write(out / "review.md", report(comparison).encode())
    print(report(comparison).splitlines()[2], out / "review.md")
    if args.ollama and any(p["key"] not in replies for p in packets):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
