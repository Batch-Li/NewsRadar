"""Offline requests shared by the feed and article-reader tests."""

import asyncio
from datetime import UTC, datetime

import httpx
import pytest


@pytest.fixture
def run_offline():
    """Run one operation with a short-lived client and an in-memory transport."""
    def run(handler, operation, **client_options):
        async def session():
            async with httpx.AsyncClient(
                transport=httpx.MockTransport(handler), trust_env=False, **client_options
            ) as client:
                return await operation(client)

        return asyncio.run(session())

    return run


@pytest.fixture
def rss_document():
    def channel(*items):
        return (
            '<rss version="2.0" xmlns:content="http://purl.org/rss/1.0/modules/content/">'
            '<channel><title>Observatory</title>'
            + "".join(
                "<item><pubDate>Mon, 03 Jun 2024 10:15:00</pubDate>"
                + fragment + "</item>" for fragment in items
            )
            + "</channel></rss>"
        )

    return channel


@pytest.fixture
def read_rss(run_offline):
    from src.models import RSSSourceConfig
    from src.scrapers.rss import RSSScraper

    def read(body, *, registry=None, since=datetime(2024, 1, 1, tzinfo=UTC),
             headers=None, url="https://bulletin.test/sky/feed.xml", **options):
        source = RSSSourceConfig(name="Sky", url=url, **options)

        def receive(request):
            return httpx.Response(200, content=body, headers=headers)

        return run_offline(
            body if callable(body) else receive,
            lambda client: RSSScraper([source], client, registry).fetch(since),
            follow_redirects=True,
        )

    return read


@pytest.fixture
def article_exchange(monkeypatch, rss_document, read_rss):
    """Return the parsed article and the extractor's single outgoing request."""
    from src.extractors import ExtractorRegistry

    monkeypatch.setenv("NEWSRADAR_OFFLINE_KEY", "fixture-value")
    document = rss_document(
        "<title>Evening</title><link>https://observatory.test/sky</link>"
        "<description>Preview</description>"
    )

    def exchange(config, reply):
        calls = []

        def respond(request):
            if request.url.host == "bulletin.test":
                return httpx.Response(200, content=document)
            calls.append(request)
            return httpx.Response(200, json=reply)

        result = read_rss(
            respond, registry=ExtractorRegistry({"main": config}), content_extractor="main"
        )
        assert result.status == "success", result.failures
        item, = result.items
        request, = calls
        assert request.method == "POST"
        assert request.headers["authorization"] == "Bearer fixture-value"
        return item, request

    return exchange
