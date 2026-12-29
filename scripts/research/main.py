"""Isolated worker entry point. Only the launcher selects live access."""
import json
from pathlib import Path
import sys
from urllib.error import HTTPError, URLError

if not __package__:
    # Python -I omits the script directory. Trust only the bundled package.
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    __package__ = "research"

from . import athlete_hints, provider


DEFAULT_FORMAT = ("athlete_hint", "nhl", 1)
HANDLERS = {("athlete_hint", topic, 1): athlete_hints.candidates
            for topic in (*athlete_hints.LEAGUES, "all")}


def candidates(job, live=False):
    key = DEFAULT_FORMAT
    if "format" in job:
        spec = job["format"]
        key = (spec["contentType"], spec["topic"], spec["schemaVersion"])
    if key not in HANDLERS:
        raise ValueError("Unsupported research format")
    yield from HANDLERS[key](job, provider.search if live else None)


def run():
    job = json.loads(sys.stdin.readline())
    live = sys.argv[1:] == ["--production"]
    try:
        for candidate in candidates(job, live):
            print(json.dumps(candidate), flush=True)
    except Exception as error:
        if not live:
            raise
        # No provider bodies, error messages, or untrusted URLs in production logs.
        failure = "worker"
        if isinstance(error, HTTPError):
            failure = f"HTTP {error.code}"
        elif isinstance(error, TimeoutError):
            failure = "timeout"
        elif isinstance(error, URLError):
            failure = "connection"
        elif isinstance(error, json.JSONDecodeError):
            failure = "invalid response"
        elif isinstance(error, KeyError):
            failure = "missing response field"
        print(json.dumps({"event": "research_failure", "run": job.get("runId"),
                          "error": type(error).__name__}), file=sys.stderr, flush=True)
        print(json.dumps({"failure": failure}), flush=True)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(run())
