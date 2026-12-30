import io
from datetime import UTC, datetime

import feedparser
import httpx
import pytest

from src.models import GoogleNewsConfig, RSSSourceConfig
from src.scrapers.google_news import GoogleNewsScraper
from src.scrapers.rss import RSSScraper


@pytest.fixture(params=["rss", "google"])
def read_feed(request, run_offline):
    def read(data, mime="application/rss+xml"):
        def serve(req):
            return httpx.Response(200, content=data, headers={"Content-Type": mime})

        async def fetch(client):
            if request.param == "rss":
                sources = [RSSSourceConfig(name="Sky", url="https://sky.test/feed")]
                scraper = RSSScraper(sources, client)
            else:
                scraper = GoogleNewsScraper(GoogleNewsConfig(enabled=True, query="stars"), client)
            return await scraper.fetch(datetime(2024, 1, 1, tzinfo=UTC))

        return run_offline(serve, fetch)

    return read


@pytest.mark.parametrize(("data", "mime", "status"), [
    (b"<rss version='2.0'><channel/></rss>", "application/rss+xml", "empty"),
    (b"<feed xmlns='http://www.w3.org/2005/Atom'/>", "application/atom+xml", "empty"),
    (b"<rss/>", "text/plain", "empty"),
    (b"<html><body>Login</body></html>", "text/html", "failure"),
    (b"<rss><channel>", "application/xml", "failure"),
    (b"", "application/rss+xml", "failure"),
    (b'{"error":"limit"}', "application/json", "failure"),
])
def test_only_recognizable_feeds_count_as_empty(read_feed, data, mime, status):
    report = read_feed(data, mime)
    assert report.status == status
    assert not report.items
    assert bool(report.failures) == (status == "failure")


def test_parse_receives_bytes_not_a_filename(read_feed, tmp_path, monkeypatch):
    bait = tmp_path / "cache.xml"
    bait.write_bytes(b"<rss version='2.0'><channel/></rss>")
    raw = bytes(bait)
    inputs = []
    parse = feedparser.parse

    def observe(stream, **kwargs):
        inputs.append(stream)
        return parse(stream, **kwargs)

    monkeypatch.setattr(feedparser, "parse", observe)
    report = read_feed(raw)
    assert inputs and all(isinstance(stream, io.BytesIO) for stream in inputs)
    assert report.status == "failure"
    assert not report.items
