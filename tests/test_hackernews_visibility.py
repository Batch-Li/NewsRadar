"""Exercise filtering before any comment I/O, alongside a live story."""

import asyncio
from datetime import datetime, timezone

import httpx
import pytest

from src.models import HackerNewsConfig
from src.scrapers.hackernews import HackerNewsScraper


@pytest.mark.parametrize(
    "excluded",
    [
        {"dead": True},
        {"deleted": True},
        {"type": "job"},
        {"type": "comment"},
        {"score": 19},
        {"time": 1735689599},
    ],
)
def test_only_the_eligible_story_triggers_a_comment_lookup(excluded):
    common = dict(type="story", title="Station news", score=21, by="lin", time=1735689650)
    payloads = {
        "/v0/topstories.json": [30, 40],
        "/v0/item/30.json": {**common, "id": 30, "kids": [31], **excluded},
        "/v0/item/40.json": {**common, "id": 40, "kids": [41]},
        "/v0/item/41.json": {"id": 41, "by": "mei", "type": "comment", "text": "Live"},
    }
    calls = []

    def serve(request):
        calls.append(request.url.path)
        return httpx.Response(200, json=payloads[request.url.path])

    async def collect():
        async with httpx.AsyncClient(transport=httpx.MockTransport(serve)) as client:
            scraper = HackerNewsScraper(HackerNewsConfig(min_score=20), client)
            return await scraper.fetch(datetime(2025, 1, 1, tzinfo=timezone.utc))

    result = asyncio.run(collect())
    assert sorted(calls) == sorted(payloads)
    assert result.status == "success"
    assert [item.id for item in result.items] == ["hackernews:story:40"]
    assert result.items[0].comments[0].text == "Live"
