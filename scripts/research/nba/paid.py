"""One capped editorial benchmark. Separate from production research and its daily ledger."""
import argparse
import fcntl
import json
import os
from urllib.request import Request, build_opener, ProxyHandler

from .refine import NoRedirect, ROSTER, ROOT, compare, packet, report, structured_prompt
from ..sources import encode, write

MODEL = "claude-sonnet-4-6"
MAX_OUTPUT = 400
MAX_CENTS = 25


def send(prompt, key):
    body = dict(model=MODEL, max_tokens=MAX_OUTPUT, temperature=0,
                messages=[dict(role="user", content=prompt)])
    req = Request("https://api.anthropic.com/v1/messages", encode(body), headers={
        "x-api-key": key, "anthropic-version": "2023-06-01", "Content-Type": "application/json"})
    with build_opener(ProxyHandler({}), NoRedirect()).open(req, timeout=90) as response:
        return json.load(response)


def charge(result):
    usage = result["usage"]
    inputs, outputs = usage["input_tokens"], usage["output_tokens"]
    if (result["model"] != MODEL or type(inputs) != int or inputs <= 0 or
            type(outputs) != int or not 0 <= outputs <= MAX_OUTPUT or
            usage.get("cache_creation_input_tokens") or usage.get("cache_read_input_tokens") or
            usage.get("server_tool_use")):
        raise ValueError("Unconfirmed usage")
    return inputs * 3 + outputs * 15


def run(batch, out, cap, key):
    return run_prompts(editorial_prompts(batch), out, cap, key)


def editorial_prompts(batch):
    for subject in batch["subjects"]:
        rows = [r for r in batch["candidates"] if r["athleteId"] == subject["id"]]
        if not rows:
            continue
        request = packet(rows)
        digest = request["key"]
        prompt, _ = structured_prompt(request["prompt"])
        yield digest, prompt


def run_prompts(prompts, out, cap, key):
    if not 1 <= cap <= MAX_CENTS:
        raise ValueError("Invalid cent limit")
    ledger = out / "ledger.json"
    state = json.loads(ledger.read_bytes()) if ledger.exists() else dict(
        limitMicros=cap * 10000, spentMicros=0, holdMicros=0, replies={})
    if state["holdMicros"]:
        raise RuntimeError("Unsettled request. Verify billing before continuing.")
    limit = min(state["limitMicros"], cap * 10000)
    for digest, prompt in prompts:
        if digest in state["replies"]:
            continue
        # Conservative UTF-8 byte allowance plus message framing, no tools or caching.
        hold = (len(prompt.encode()) + 512) * 3 + MAX_OUTPUT * 15
        if state["spentMicros"] + hold > limit:
            break
        state.update(holdMicros=hold, pending=digest)
        write(ledger, encode(state))
        result = send(prompt, key)
        cost = charge(result)
        if cost > hold:
            raise ValueError("Usage exceeded reservation")
        state.update(spentMicros=state["spentMicros"] + cost, holdMicros=0, pending=None)
        reply = dict(model=MODEL, inputTokens=result["usage"]["input_tokens"],
                     outputTokens=result["usage"]["output_tokens"], apiCostUsd=cost / 1000000, templates={})
        state["replies"][digest] = reply
        write(ledger, encode(state))
        text = "".join(b["text"] for b in result["content"] if b["type"] == "text").strip()
        try:
            reply["templates"] = json.loads(text.removeprefix("```json").removesuffix("```"))
        except json.JSONDecodeError:
            reply["error"] = "Invalid JSON"
        write(ledger, encode(state))
        print(f'{len(state["replies"])} calls, USD {state["spentMicros"]/1000000:.6f}', flush=True)
    return state


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cap-cents", type=int, required=True, choices=range(1, MAX_CENTS+1))
    args = parser.parse_args()
    directory = ROOT / ".research/nba"
    out = directory / "refined" / MODEL
    batch = json.loads((directory / "deterministic/drafts.json").read_bytes())
    roster = {p["id"]: p["answers"] for p in json.loads(ROSTER.read_bytes())}
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        parser.error("ANTHROPIC_API_KEY required")
    out.mkdir(parents=True, exist_ok=True)
    with (out / "run.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        state = run(batch, out, args.cap_cents, key)
        comparison = compare(batch, state["replies"], roster)
        write(out / "comparison.json", encode(comparison))
        write(out / "review.md", report(comparison).encode())
        print(report(comparison).splitlines()[2])


if __name__ == "__main__":
    main()
