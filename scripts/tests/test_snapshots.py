import hashlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from urllib.error import HTTPError
from unittest.mock import Mock, patch

from scripts.research.identity import PlayerIdentity
from scripts.research.snapshots import collect
from scripts.research.sources import Sources
from scripts.tests.test_discovery import fixture


PLAYER = PlayerIdentity("nhl", "nhl:1234567", "Jordan Smith", (), {"nhl": "1234567"})
PROFILE = "https://www.nhl.com/player/1234567"
BIO = "https://en.wikipedia.org/wiki/Jordan_Smith"
ENTITY = fixture("P739", "1234567", biography=BIO)
PAGE = b'<meta content="2024-02-01" property="article:published_time">Jordan Smith'


def response(body=b"", status=200, **headers):
    stream = io.BytesIO(body)
    stream.status = status
    stream.headers = headers
    return stream


class SnapshotTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name)
        self.fetch = Mock()
        self.pointer = self.path / (hashlib.sha256(PROFILE.encode()).hexdigest() + ".json")
        sleep = patch("scripts.research.sources.time.sleep")
        self.sleep = sleep.start()
        self.addCleanup(sleep.stop)

    def cache(self, **options):
        return Sources(self.path, transport=self.fetch, **options)

    def test_redirect_provenance_and_offline_replay(self):
        self.fetch.side_effect = [response(), response(status=302, Location="/new"), response(PAGE)]
        first = collect(self.cache(), PLAYER)
        record, = first["sources"]
        self.assertEqual(record["url"], PROFILE)
        self.assertEqual(record["finalUrl"], "https://www.nhl.com/new")
        self.assertEqual(record["publishedAt"], "2024-02-01")
        self.assertEqual(record["sha256"], hashlib.sha256(PAGE).hexdigest())
        self.assertEqual(record["sourceId"], self.pointer.stem)
        self.assertTrue(record["retrievedAt"])
        self.assertEqual(first, collect(self.cache(offline=True), PLAYER))
        self.assertEqual(self.fetch.call_count, 3)

    def test_private_redirect_and_cross_host_restrictions(self):
        for location in ("https://127.0.0.1/", "http://www.nhl.com/x", "https://www.nhl.com@localhost/x"):
            self.fetch.side_effect = [response(), response(status=301, Location=location)]
            self.assertTrue(collect(self.cache(), PLAYER)["failures"])
            self.assertFalse(self.pointer.exists())
        self.fetch.side_effect = [response(), response(status=307, Location=BIO),
                                  response(b"User-agent: *\nDisallow: /wiki/")]
        self.assertEqual(collect(self.cache(), PLAYER)["failures"][0]["error"], "PermissionError")
        self.assertEqual(self.fetch.call_count, 9)

    def test_bounds(self):
        self.fetch.side_effect = [response()] + [response(status=302, Location=PROFILE) for _ in range(5)]
        self.assertTrue(collect(self.cache(), PLAYER)["failures"])
        with patch("scripts.research.sources.LIMIT", 3):
            self.fetch.side_effect = [response(), response(b"1234")]
            self.assertTrue(collect(self.cache(), PLAYER)["failures"])
        self.assertFalse(self.pointer.exists())

    def test_throttling_partial_completion_and_missing_replay(self):
        self.fetch.side_effect = [response(), response(status=429, **{"Retry-After": "60"}),
                                  response(), response(PAGE)]
        cache = self.cache()
        first = collect(cache, PLAYER, ENTITY)
        self.assertEqual(first["failures"][0]["error"], "HTTP 429")
        self.assertEqual(first["sources"][0]["url"], BIO)
        with self.assertRaises(PermissionError):
            cache.get("other", PROFILE + "/other")
        replay = collect(self.cache(offline=True), PLAYER, ENTITY)
        self.assertEqual(replay["sources"], first["sources"])
        self.assertEqual(replay["failures"][0]["error"], "FileNotFoundError")
        self.assertEqual(self.fetch.call_count, 4)

    def test_refresh_preserves_last_good_response_on_failure(self):
        self.fetch.side_effect = [response(), response(PAGE), response(), TimeoutError(),
                                  response(), response(b"new")]
        first = collect(self.cache(), PLAYER)
        self.assertTrue(collect(self.cache(refresh=True), PLAYER)["failures"])
        self.assertEqual(first, collect(self.cache(), PLAYER))
        updated = collect(self.cache(refresh=True), PLAYER)
        self.assertNotEqual(first["sources"][0]["sha256"], updated["sources"][0]["sha256"])
        self.assertEqual(updated, collect(self.cache(offline=True, refresh=True), PLAYER))

    def test_corrupt_pointer_and_body(self):
        self.fetch.side_effect = [response(), response(PAGE)]
        record = collect(self.cache(), PLAYER)["sources"][0]
        body = self.path / record["sha256"]
        body.write_bytes(b"bad")
        offline = self.cache(offline=True)
        self.assertTrue(collect(offline, PLAYER)["failures"])
        body.unlink()
        self.assertTrue(collect(offline, PLAYER)["failures"])
        for invalid in ("{", "[]", json.dumps(dict(record, sha256="../x"))):
            self.pointer.write_text(invalid)
            self.assertEqual(collect(offline, PLAYER)["failures"][0]["error"], "ValueError")
        self.assertEqual(self.fetch.call_count, 2)

    def test_legacy_pointer_replays_without_fetch(self):
        digest = hashlib.sha256(PAGE).hexdigest()
        (self.path / digest).write_bytes(PAGE)
        self.pointer.write_text(json.dumps(dict(url=PROFILE, sha256=digest,
                                                retrievedAt="2025-01-01T00:00:00+00:00")))
        result = collect(self.cache(offline=True), PLAYER)
        self.assertEqual(result["sources"][0]["publishedAt"], "2024-02-01")
        self.fetch.assert_not_called()

    def test_http_errors_and_crawl_delay(self):
        self.fetch.side_effect = [
            response(b"User-agent: *\nCrawl-delay: 5"),
            HTTPError(PROFILE, 302, "Moved", {"Location": "/new"}, io.BytesIO()),
            HTTPError(PROFILE, 403, "Forbidden", {}, io.BytesIO()),
        ]
        with patch("scripts.research.sources.time.monotonic", return_value=100):
            result = collect(self.cache(), PLAYER)
        self.assertEqual(result["failures"][0]["error"], "HTTP 403")
        self.assertEqual(self.sleep.call_args.args, (5,))
        self.assertFalse(self.pointer.exists())
