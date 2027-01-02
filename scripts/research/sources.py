"""Fetch public JSON once and retain immutable, content-addressed snapshots."""
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
import tempfile
import time
from urllib.request import Request, urlopen


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        f.write(data)
    Path(f.name).replace(path)


def encode(data):
    return (json.dumps(data, sort_keys=True, indent=2, ensure_ascii=False, allow_nan=False) + "\n").encode()


class Sources:
    def __init__(self, directory, offline=False, refresh=False):
        self.directory = directory
        self.offline = offline
        self.refresh = refresh
        self.records = {}
        self.last = 0

    def get(self, key, url, *, csv=False, html=False, array=False):
        pointer = self.directory / (hashlib.sha256(url.encode()).hexdigest() + ".json")
        if pointer.exists() and not self.refresh:
            record = json.loads(pointer.read_bytes())
            body = (self.directory / record["sha256"]).read_bytes()
            if record["url"] != url or hashlib.sha256(body).hexdigest() != record["sha256"]:
                raise ValueError(f"{key}: cache integrity check failed")
            value = body.decode("utf-8-sig") if csv or html else json.loads(body)
        else:
            if self.offline:
                raise FileNotFoundError(f"{key}: no cached response")
            time.sleep(max(0, 1 - (time.monotonic() - self.last)))
            self.last = time.monotonic()
            request = Request(url, headers={"User-Agent": "SportsQuizResearch/1.0 (https://github.com/basdeo27/SportsQuiz)",
                                            "Accept": "text/html" if html else "text/csv" if csv else "application/json"})
            with urlopen(request, timeout=25) as response:
                body = response.read(12_000_001)
            if len(body) > 12_000_000:
                raise ValueError(f"{key}: response too large")
            value = body.decode("utf-8-sig") if csv or html else json.loads(body)
            if not (csv or html) and (not isinstance(value, list if array else dict) or "error" in value):
                raise ValueError(f"{key}: unexpected source response")
            digest = hashlib.sha256(body).hexdigest()
            record = dict(url=url, sha256=digest, retrievedAt=datetime.now(timezone.utc).isoformat())
            write(self.directory / digest, body)
            write(pointer, encode(record))
        self.records[key] = record
        return value
