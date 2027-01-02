"""Private per-issue counters. Never store prompts, tool output or model responses."""
import json
from statistics import median
import time


def counters(output):
    counts = dict(input=0, cached=0, output=0, commands=0, turns=0)
    invalid = False
    for line in output.splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if not isinstance(event, dict):
            continue
        item = event.get("item")
        if event.get("type") == "item.completed" and isinstance(item, dict):
            counts["commands"] += item.get("type") == "command_execution"
        if event.get("type") != "turn.completed":
            continue
        usage = event.get("usage")
        if not isinstance(usage, dict):
            invalid = True
            continue
        values = [usage.get(k) for k in ("input_tokens", "cached_input_tokens", "output_tokens")]
        if not all(type(x) is int and x >= 0 for x in values) or values[1] > values[0]:
            invalid = True
            continue
        counts["turns"] += 1
        for key, value in zip(("input", "cached", "output"), values):
            counts[key] += value
    counts["complete"] = bool(counts["turns"]) and not invalid
    return counts


def scope(files):
    kinds = {"frontend" if f.startswith("frontend/") else "backend" if f.endswith(".kt")
             else "python" if f.endswith(".py") else "docs" for f in files}
    return next(iter(kinds)) if len(kinds) == 1 else "mixed"


class Usage:
    def __init__(self, directory):
        self.root = directory / "usage"

    def load(self, number):
        path = self.root / f"{number}.json"
        return json.loads(path.read_text()) if path.exists() else None

    def write(self, record):
        self.root.mkdir(mode=0o700, exist_ok=True)
        path = self.root / f'{record["number"]}.json'
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(record))
        tmp.replace(path)

    def start(self, number, files):
        record = self.load(number) or dict(number=number, attempts=[], scope=scope(files))
        if record["scope"] != scope(files):
            record["scope"] = "mixed"
        record["status"] = "running"
        record["attempts"].append(dict(started=time.time(), complete=False))
        self.write(record)

        def record_output(output, success):
            attempt = record["attempts"][-1]
            attempt.update(counters(output))
            attempt["complete"] = attempt["complete"] and success
            self.write(record)
        return record_output

    def status(self, number, status):
        record = self.load(number)
        if record:
            record["status"] = status
            self.write(record)

    def rows(self):
        history = {}
        records = [json.loads(path.read_text()) for path in self.root.glob("[0-9]*.json")]
        for record in sorted(records, key=lambda r: r["attempts"][0]["started"]):
            attempts = record["attempts"]
            inputs, cached, outputs, commands = [
                sum(a.get(key, 0) for a in attempts) for key in ("input", "cached", "output", "commands")]
            total = inputs + outputs
            fresh = total - cached
            prior = history.setdefault(record["scope"], [])
            flags = []
            if not all(a["complete"] for a in attempts):
                flags.append("incomplete usage")
            else:
                if len(prior) >= 5:
                    for i, label in enumerate(("total", "uncached + output")):
                        baseline = median(pair[i] for pair in prior[-20:])
                        value = (total, fresh)[i]
                        if baseline and value >= 2 * baseline:
                            flags.append(f"high {label} ({value / baseline:.1f}x median {baseline:,.0f})")
                else:
                    flags.append(f"building baseline {len(prior)}/5")
                if record["status"] == "merged":
                    prior.append((total, fresh))
            if len(attempts) > 1:
                flags.append("retry")
            if any(flag.startswith("high ") for flag in flags):
                if len(attempts) > 1:
                    flags.append("inspect repeated work across attempts")
                elif cached > total / 2:
                    flags.append("check repeated context and long tool transcripts")
                elif outputs > inputs - cached:
                    flags.append("check generated changes and report length")
                else:
                    flags.append("narrow file reads and command output")
            summary = (f"{total:,} tokens reported ({inputs:,} input including {cached:,} cached, "
                       f"{outputs:,} output) | attempts {len(attempts)} | commands {commands} | "
                       + ", ".join(flags or ["within range"]))
            yield record, summary

    def report(self, number):
        for record, summary in self.rows():
            if record["number"] == number:
                return "\n\n### Codex usage\n" + summary
        return ""

    def history(self):
        def date(record):
            return time.strftime("%Y-%m-%d", time.gmtime(record["attempts"][0]["started"]))
        return "\n".join(f'{date(r)} #{r["number"]} {r["scope"]} {r["status"]} | {summary}'
                         for r, summary in self.rows()) or "No dispatcher usage recorded yet."
