"""Revalidate saved benchmark replies against current drafts without making API calls."""
import hashlib
import json

from .collector import ROOT, ROSTER
from .generate import TITLES
from .refine import compare
from ..sources import encode, write
from .structured import display


def validate(batch, roster, model, replies):
    result = compare(batch, replies, roster)
    rows = result["results"]
    if any(r["status"] == "pending" for r in rows):
        raise ValueError(f"Missing matching responses for {model}. Check the original prompts.")
    if any(u["model"] != model for u in result["usage"].values()):
        raise ValueError(f"Unexpected response model for {model}")
    cards = {r["original"]["index"]: dict(status=r["status"], value=r.get("text") or r.get("reason"))
             for r in rows}
    if len(cards) != len(batch["candidates"]):
        raise ValueError("Duplicate or unmatched clue IDs")
    return dict(cards=cards, passed=sum(c["status"] == "review" for c in cards.values()),
                cost=round(sum(u["apiCostUsd"] for u in result["usage"].values()), 6))


def main():
    base = ROOT / ".research/nba"
    out = base / "refined"
    raw = (base / "deterministic/drafts.json").read_bytes()
    batch = json.loads(raw)
    roster = {p["id"]: p["answers"] for p in json.loads(ROSTER.read_bytes())}
    local = "qwen3:8b"
    paid = "claude-sonnet-4-6"
    cache = out / ("ollama-v2-" + hashlib.sha256(local.encode()).hexdigest()[:12])
    models = {
        "Qwen3 8B": validate(batch, roster, local, json.loads((cache / "responses.json").read_bytes())),
        "Claude Sonnet 4.6": validate(batch, roster, paid, json.loads((out / paid / "ledger.json").read_bytes())["replies"]),
    }
    lines = ["# Qwen3 8B and Claude Sonnet 4.6", "",
             "Saved rewrites of the original text alongside current deterministic cards. Structural passes need editorial review.",
             "", "| Category | Qwen3 8B passes | Sonnet passes |", "|---|---:|---:|"]
    for category, title in TITLES.items():
        ids = [r["index"] for r in batch["candidates"] if r["category"] == category]
        counts = [sum(m["cards"][i]["status"] == "review" for i in ids) for m in models.values()]
        lines.append(f"| {title} | {counts[0]}/{len(ids)} | {counts[1]}/{len(ids)} |")
    for subject in batch["subjects"]:
        lines.extend(["", "## " + subject["name"]])
        for row in batch["candidates"]:
            if row["athleteId"] != subject["id"]:
                continue
            lines.extend(["", "### " + TITLES[row["category"]], "", "**Current card**", "",
                          *("- " + part for part in display(row["dailyHint"])), "",
                          "**Original model input**", "", row["text"]])
            for name, model in models.items():
                card = model["cards"][row["index"]]
                prefix = "Rejected · " if card["status"] == "rejected" else ""
                lines.extend(["", "**" + name + "**", "", prefix + card["value"]])
    write(out / "sonnet-vs-qwen.md", ("\n".join(lines) + "\n").encode())
    write(out / "sonnet-vs-qwen.json", encode(dict(models=models, digest=hashlib.sha256(raw).hexdigest())))
    for name, model in models.items():
        print(name, model["passed"], "passed, original API cost USD", model["cost"])


if __name__ == "__main__":
    main()
