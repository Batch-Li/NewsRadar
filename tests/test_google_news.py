"""Exercise the RSS search interface with a local HTTP transport."""

import asyncio
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime

import httpx
import pytest

from src.models import GoogleNewsConfig, SourceType
from src.scrapers.google_news import GoogleNewsScraper


START = datetime(2025, 4, 8, 12, tzinfo=timezone.utc)


def entry(name, when=START):
    return f"""
      <item>
        <title>{name} &amp; markets</title>
        <link>https://press.example/{name}</link>
        <pubDate>{format_datetime(when)}</pubDate>
        <source url="https://press.example">The Press</source>
        <description><![CDATA[<b>Local</b> news &amp; events]]></description>
      </item>"""


def search(*stories, since=START, status=200, **settings):
    feed = '<rss version="2.0"><channel>' + "".join(stories) + "</channel></rss>"
    requests = []
    config = GoogleNewsConfig(**{"enabled": True, "query": "coffee price", **settings})

    def rss(request):
        requests.append(request.url)
        return httpx.Response(status, text=feed, headers={"Content-Type": "application/rss+xml"})

    async def get():
        async with httpx.AsyncClient(transport=httpx.MockTransport(rss)) as client:
            return await GoogleNewsScraper(config, client).fetch(since)

    return asyncio.run(get()), requests


def test_recent_window_rounds_up_to_whole_hours():
    cutoff = datetime.now(timezone.utc) - timedelta(hours=4, minutes=10)
    _, urls = search(since=cutoff)
    url, = urls
    assert url.host == "news.google.com" and url.path == "/rss/search"
    assert url.params["q"] == "coffee price when:5h"


def test_long_window_uses_calendar_date():
    cutoff = datetime.now(timezone.utc) - timedelta(days=20)
    _, urls = search(since=cutoff)
    assert urls[0].params["q"] == f"coffee price after:{cutoff.date()}"


@pytest.mark.parametrize(("override", "edition"), [(None, "CA:fr"), ("BE:fr", "BE:fr")])
def test_language_country_and_edition(override, edition):
    _, urls = search(language="fr", country="CA", ceid=override)
    params = urls[0].params
    assert (params["hl"], params["gl"], params["ceid"]) == ("fr", "CA", edition)


def test_rss_entry_preserves_source_profile_and_decoded_body():
    result, _ = search(entry("Trade"), profile="retail", category="commodities")
    assert result.status == "success"
    item, = result.items
    assert item.source_type == SourceType.GOOGLE_NEWS
    assert item.id.startswith("google_news:article:")
    assert str(item.url) == "https://press.example/Trade"
    assert item.title == "Trade & markets"
    assert item.author == item.metadata["source_name"] == "The Press"
    assert item.content == "Local news & events"
    assert item.published_at == START
    assert item.profile == "retail"
    assert item.metadata["gn_query"] == "coffee price"
    assert item.metadata["category"] == "commodities"


@pytest.mark.parametrize("settings", [{"enabled": False}, {"query": "\n  "}])
def test_invalid_search_is_not_submitted(settings):
    result, requests = search(**settings)
    assert not requests and not result.items and not result.failures


def test_server_error_is_distinct_from_an_empty_feed():
    result, _ = search(entry("Trade"), status=503)
    assert result.status == "failure" and not result.items
    assert "503" in result.failures["search"]


@pytest.mark.parametrize("missing", [
    "<title>Trade &amp; markets</title>",
    "<link>https://press.example/Trade</link>",
])
def test_incomplete_entries_are_skipped_individually(missing):
    result, _ = search(entry("Trade").replace(missing, ""), entry("Valid"))
    assert [item.title for item in result.items] == ["Valid & markets"]


@pytest.mark.parametrize("expired", [False, True])
def test_limit_counts_only_items_within_the_precise_time_window(expired):
    stories = [entry(name) for name in ("A", "B", "C")]
    if expired:
        stories.insert(0, entry("Old", START - timedelta(seconds=1)))
    result, _ = search(*stories, max_results=2)
    assert [item.title for item in result.items] == ["A & markets", "B & markets"]


def test_date_without_offset_is_interpreted_as_utc():
    story = entry("Local").replace(" +0000</pubDate>", "</pubDate>")
    result, _ = search(story)
    assert result.items[0].published_at == START
    assert result.items[0].published_at.utcoffset() == timedelta(0)
