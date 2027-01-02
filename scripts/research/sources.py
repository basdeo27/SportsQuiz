"""Fetch public JSON once and retain immutable, content-addressed snapshots."""
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
import tempfile
import time
import re
from urllib.error import HTTPError
from urllib.parse import urljoin, urlsplit
from urllib.request import Request, HTTPRedirectHandler, build_opener
from urllib.robotparser import RobotFileParser

from .discovery import PUBLISHERS


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        f.write(data)
    Path(f.name).replace(path)


def encode(data):
    return (json.dumps(data, sort_keys=True, indent=2, ensure_ascii=False, allow_nan=False) + "\n").encode()


HOSTS = PUBLISHERS | {"www." + h for h in PUBLISHERS} | {
    "en.wikipedia.org", "www.wikidata.org", "query.wikidata.org",
    "api-web.nhle.com", "search.d3.nhle.com", "site.web.api.espn.com",
    "raw.githubusercontent.com",
}
AGENT = "SportsQuizResearch/1.0 (https://github.com/basdeo27/SportsQuiz)"
LIMIT = 12_000_000


class _ManualRedirects(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


# Never let urllib follow a Location before checking the next destination.
def urlopen(request, timeout):
    return build_opener(_ManualRedirects()).open(request, timeout=timeout)


def public_host(url):
    parts = urlsplit(url)
    host = parts.netloc.lower().removesuffix(":443")
    if (parts.scheme != "https" or host not in HOSTS or len(url) > 8192
            or re.search(r'[\\\x00-\x20\x7f]', url)):
        raise ValueError("Restricted source URL")
    return host


def _decode(body, text, array):
    if text:
        return body.decode("utf-8-sig")
    value = json.loads(body)
    if not isinstance(value, list if array else dict) or "error" in value:
        raise ValueError("Unexpected source response")
    return value


class Sources:
    def __init__(self, directory, offline=False, refresh=False, *, transport=None):
        self.directory = Path(directory)
        self.offline = offline
        self.refresh = refresh
        self.transport = transport or urlopen
        self.records = {}
        self.last = float("-inf")
        self.ready = {}
        self.blocked = set()
        self.rules = {}

    def _access(self, host, url):
        if host not in self.rules:
            parser = RobotFileParser()
            try:
                body, _, _ = self._fetch(f"https://{host}/robots.txt", "text/plain", robots=True)
                parser.parse(body.decode("utf-8-sig").splitlines())
            except HTTPError as error:
                if error.code not in (404, 410):
                    raise
                parser.allow_all = True
            self.rules[host] = parser
        rules = self.rules[host]
        if not rules.can_fetch(AGENT, url):
            raise PermissionError("Disallowed by robots.txt")
        rate = rules.request_rate(AGENT)
        delay = rules.crawl_delay(AGENT) or 1
        if rate:
            if not rate.requests or rate.seconds > 25 * rate.requests:
                raise PermissionError("Request rate exceeds fetch budget")
            delay = max(delay, rate.seconds / rate.requests)
        if delay > 25:
            raise PermissionError("Crawl delay exceeds fetch budget")
        return delay

    def _fetch(self, url, accept, *, check_access=False, robots=False):
        for hop in range(5):
            host = public_host(url)
            if host in self.blocked:
                raise PermissionError("Host unavailable for this run")
            delay = self._access(host, url) if check_access else 1
            ready = max(self.last + 1, self.ready.get(host, 0) + delay)
            time.sleep(max(0, ready - time.monotonic()))
            self.last = self.ready[host] = time.monotonic()
            request = Request(url, headers={"User-Agent": AGENT, "Accept": accept})
            try:
                response = self.transport(request, timeout=25)
            except HTTPError as error:
                response = error
            with response:
                status = getattr(response, "status", 200)
                headers = getattr(response, "headers", {})
                if status in (301, 302, 303, 307, 308):
                    location = headers.get("Location")
                    if headers.get("Retry-After"):
                        self.blocked.add(host)
                        raise PermissionError("Redirect deferred by host")
                    if robots or not location or hop == 4:
                        raise ValueError("Invalid or excessive redirects")
                    url = urljoin(url, location)
                    continue
                if status != 200:
                    if status in (401, 403, 429, 451, 503) or headers.get("Retry-After"):
                        self.blocked.add(host)
                    raise HTTPError(url, status, "Source unavailable", headers, None)
                length = headers.get("Content-Length")
                if length is not None and int(length) > LIMIT:
                    raise ValueError("Response too large")
                body = response.read(LIMIT + 1)
                if length is not None and len(body) != int(length):
                    raise ValueError("Incomplete response")
                if len(body) > LIMIT or not body and not robots:
                    raise ValueError("Invalid response size")
                return body, url, headers

    def _cached(self, pointer, url):
        try:
            with pointer.open("rb") as stream:
                metadata = stream.read(65537)
            if len(metadata) > 65536:
                raise ValueError
            record = json.loads(metadata)
            digest = record["sha256"]
            if (record["url"] != url or not re.fullmatch("[a-f0-9]{64}", digest)
                    or datetime.fromisoformat(record["retrievedAt"]).tzinfo is None):
                raise ValueError
            if "sourceId" in record and record["sourceId"] != pointer.stem:
                raise ValueError
            if "publishedAt" in record and not isinstance(record["publishedAt"], str):
                raise ValueError
            if not isinstance(record.get("finalUrl", url), str):
                raise ValueError
            if "finalUrl" in record:
                public_host(record["finalUrl"])
            with (self.directory / digest).open("rb") as stream:
                body = stream.read(LIMIT + 1)
            if len(body) > LIMIT or hashlib.sha256(body).hexdigest() != digest:
                raise ValueError
            return {k: record[k] for k in ("url", "finalUrl", "sha256", "retrievedAt", "publishedAt")
                    if k in record}, body
        except (KeyError, TypeError, ValueError, AttributeError, RecursionError) as error:
            raise ValueError("Cache integrity check failed") from error

    def get(self, key, url, *, csv=False, html=False, array=False, check_access=False, publication=None):
        pointer = self.directory / (hashlib.sha256(url.encode()).hexdigest() + ".json")
        cached = self.offline or (pointer.exists() and not self.refresh)
        if cached:
            record, body = self._cached(pointer, url)
        else:
            accept = "text/html" if html else "text/csv" if csv else "application/json"
            body, final, headers = self._fetch(url, accept, check_access=check_access)
            record = dict(sourceId=pointer.stem, url=url, finalUrl=final, sha256=hashlib.sha256(body).hexdigest(),
                          retrievedAt=datetime.now(timezone.utc).isoformat())
            if headers.get("Publication-Date"):
                record["publishedAt"] = headers.get("Publication-Date")
        value = _decode(body, csv or html, array)
        if publication and "publishedAt" not in record:
            published = publication(value)
            if published:
                record["publishedAt"] = published
        if not cached:
            write(self.directory / record["sha256"], body)
            write(pointer, encode(record))
        self.records[key] = dict(record, sourceId=pointer.stem)
        return value
