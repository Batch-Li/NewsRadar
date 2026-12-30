"""A draft must not interrupt the release feed."""

import asyncio
from datetime import datetime, timezone

import httpx
import pytest

from src.models import GitHubSourceConfig, SourceType
from src.scrapers.github import GitHubScraper


@pytest.mark.parametrize("draft", [{"published_at": None}, {}])
def test_release_feed_survives_a_gap_in_publication_dates(draft):
    since = datetime(2025, 3, 14, tzinfo=timezone.utc)
    source = GitHubSourceConfig(type="repo_releases", owner="river", repo="boat", profile="oss")

    def version(n, **fields):
        return {
            "id": n,
            "tag_name": f"v{n}",
            "name": f"Boat {n}",
            "html_url": f"https://github.com/river/boat/releases/tag/v{n}",
            "author": {"login": "captain"},
            "body": "Improve navigation",
            **fields,
        }

    def releases(request):
        assert request.url.path == "/repos/river/boat/releases"
        return httpx.Response(200, json=[
            version(4, published_at="2025-03-15T12:30:00Z"),
            version(3, draft=True, **draft),
            version(2, published_at="2025-03-14T09:00:00Z"),
            version(1, published_at="2025-03-13T23:59:59Z"),
        ])

    async def load():
        async with httpx.AsyncClient(transport=httpx.MockTransport(releases)) as client:
            return await GitHubScraper([source], client).fetch(since)

    result = asyncio.run(load())
    assert result.status == "success"
    assert {item.id for item in result.items} == {"github:release:4", "github:release:2"}
    for item in result.items:
        assert item.source_type == SourceType.GITHUB
        assert item.profile == "oss"
        assert item.metadata["repo"] == "river/boat"
        assert str(item.url).endswith("/" + item.metadata["tag"])
        assert item.author == "captain"
        assert item.content == "Improve navigation"
