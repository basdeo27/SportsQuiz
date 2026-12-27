"""Isolated worker entry point. Only the launcher selects live access."""
import json
from pathlib import Path
import sys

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


if __name__ == "__main__":
    for candidate in candidates(json.loads(sys.stdin.readline()), sys.argv[1:] == ["--production"]):
        print(json.dumps(candidate), flush=True)
