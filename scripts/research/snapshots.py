"""Collect discovered pages independently, using the shared URL cache for replay."""
from html.parser import HTMLParser
from http.client import HTTPException
from urllib.error import HTTPError

from .discovery import discover_sources
from .passages import extract_passages


class _Publication(HTMLParser):
    published = None

    def handle_starttag(self, tag, attrs):
        if tag != "meta" or self.published:
            return
        fields = dict(attrs)
        name = fields.get("property") or fields.get("name") or fields.get("itemprop") or ""
        if name.lower() in {"article:published_time", "datepublished", "pubdate", "publishdate"}:
            self.published = (fields.get("content") or "").strip()


def publication_date(page):
    parser = _Publication()
    try:
        parser.feed(page)
        parser.close()
    except AssertionError as error:
        raise ValueError("Malformed HTML declaration") from error
    return parser.published


def collect(sources, player, entity=None):
    discovery = discover_sources(player, entity)
    return collect_discovered(sources, player, discovery)


def collect_discovered(sources, player, discovery):
    result = dict(stableId=player.stable_id, sources=[], passages=[], failures=[], gaps=list(discovery.gaps))
    for candidate in discovery.candidates:
        key = candidate.url
        info = dict(url=key, sourceType=candidate.source_type, reason=candidate.reason)
        passages = []
        try:
            page = sources.get(key, key, html=True, check_access=True, publication=publication_date)
            record = sources.records[key]
            passages = extract_passages(page, player, record)
        except (OSError, HTTPException, ValueError, RecursionError) as error:
            failure = f"HTTP {error.code}" if isinstance(error, HTTPError) else type(error).__name__
            result["failures"].append(dict(info, error=failure))
        else:
            result["sources"].append(dict(info, **record))
            result["passages"].extend(passages)
        if not passages:
            result["gaps"].append(f"No supported passages for {player.stable_id} at {key}")
    return result
