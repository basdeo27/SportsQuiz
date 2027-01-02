"""Compare the cached Qwen pilot with a separately capped Sonnet run."""
import argparse
import fcntl
import hashlib
import json
import os

from . import creative, paid
from ..sources import encode, write

OUT = creative.OUT / paid.MODEL


def prompts(subjects):
    result = {}
    for subject in subjects.values():
        for kind, digest in subject["requests"].items():
            content, schema = creative.request(subject["facts"], kind)
            if hashlib.sha256(encode([creative.MODEL, content, schema])).hexdigest() != digest:
                raise ValueError("Prompt changed since Qwen run")
            result[digest] = content
    if len(result) != 10:
        raise ValueError("Expected ten five-clue batches")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cap-cents", type=int, choices=range(1, 26))
    args = parser.parse_args()
    subjects = json.loads((creative.OUT / "evidence.json").read_bytes())
    local = creative.review(subjects)
    queries = prompts(subjects)
    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT / "run.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if args.cap_cents:
            state = paid.run_prompts(queries.items(), OUT, args.cap_cents, os.environ["ANTHROPIC_API_KEY"])
        else:
            state = json.loads((OUT / "ledger.json").read_bytes())
    if set(queries) - state["replies"].keys():
        raise SystemExit("Partial run. Paid replies saved to ledger.")
    render(local, state)


def render(local, state):
    from ..creative_review import page
    roster = {p["id"]: p["answers"] for p in json.loads(creative.ROSTER.read_bytes())}
    subjects = json.loads((creative.OUT / "evidence.json").read_bytes())
    previous = {}
    for row in local["candidates"]:
        subject, item = row["id"].split("-")
        player = subjects[subject]["player"]
        reply = state["replies"][row["request"]]
        if reply["model"] != paid.MODEL:
            raise ValueError("Invalid model")
        values = reply["templates"]
        text = values.get(item) if isinstance(values, dict) else None
        flags = creative.issues(text, row["evidence"], player, roster.get(player["espnId"], []),
                                previous.setdefault(subject, []))
        row["sonnet"] = dict(text=text if isinstance(text, str) else "", flags=flags)
    local["reservedCost"] = sum(r["reservedMicros"] for r in state.get("unconfirmed", [])) / 1_000_000
    local["paidCost"] = round(state["spentMicros"] / 1_000_000 - local["reservedCost"], 6)
    local["paidModel"] = paid.MODEL
    local["paidUsage"] = {key: {k: v for k, v in result.items() if k != "templates"}
                          for key, result in state["replies"].items()}
    write(OUT / "comparison.json", encode(local))
    write(OUT / "comparison.html", page(local).encode())
    print(local["paidCost"], "USD", OUT / "comparison.html")


if __name__ == "__main__":
    main()
