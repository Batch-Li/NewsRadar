"""GitHub Trending page recognition, routing and daily repository identity."""

import asyncio
from datetime import datetime, timezone

import httpx
import pytest

from src.models import GitHubSourceConfig, SourceType
from src.processing.deduplication import merge_cross_source_duplicates
from src.scrapers.github import GitHubScraper


ROW = """
<article class="Box-row">
  <h2 class="h3"><a href="/fir/wood"><span>fir / </span> wood</a></h2>
  <p>Forest inventory</p>
  <span itemprop="programmingLanguage">Rust</span>
  <a href="/fir/wood/stargazers">2,014</a>
  <span class="d-inline-block float-sm-right">128 stars today</span>
</article>
"""


def scrape(responses, *charts):
    urls = []

    def route(request):
        urls.append(request.url)
        value = responses[len(urls) - 1]
        if isinstance(value, int):
            return httpx.Response(value)
        return httpx.Response(200, text=value, headers={"Content-Type": "text/html; charset=utf-8"})

    async def fetch():
        config = [GitHubSourceConfig(type="trending", **c) for c in charts or ({},)]
        async with httpx.AsyncClient(transport=httpx.MockTransport(route)) as client:
            return await GitHubScraper(config, client).fetch(datetime(2025, 6, 1, tzinfo=timezone.utc))

    return asyncio.run(fetch()), urls


def test_ranked_repository_snapshot():
    result, _ = scrape([ROW], {"category": "languages", "profile": "oss"})
    assert result.status == "success"
    item, = result.items
    assert item.id == f"github:trending:{item.published_at.date()}:fir/wood"
    assert item.source_type == SourceType.GITHUB
    assert item.title == "fir/wood"
    assert item.author == "fir"
    assert str(item.url) == "https://github.com/fir/wood"
    assert "Forest inventory" in item.content and "128 stars today" in item.content
    assert item.profile == "oss"
    expected = {
        "stars_period": 128, "stars_total": "2,014", "language": "Rust",
        "trending_period": "daily", "chart_rank": 1, "chart_size": 1, "category": "languages",
    }
    assert expected.items() <= item.metadata.items()


@pytest.mark.parametrize("message", [
    "No trending repositories",
    "It looks like we don’t\n  have any trending repositories for Erlang.",
])
def test_an_explicit_empty_state_is_a_valid_chart(message):
    document = f"""
      <html><head><title>Trending repositories on GitHub today · GitHub</title></head>
      <body><main><div class="Box"><section class="blankslate">
      <h3 class="blankslate-heading">{message}</h3>
      </section></div></main></body></html>"""
    result, _ = scrape([document])
    assert result.status == "empty"
    assert result.successful == 1
    assert not result.items and not result.failures


@pytest.mark.parametrize("page", [
    "",
    "<html><body>Upstream server unavailable</body></html>",
    '<article class="Box-row"><h2>Unknown</h2></article>',
    ROW.replace('href="/fir/wood"', 'href="/fir/wood/issues"'),
    ROW.replace('href="/fir/wood"', 'href="https://example.org/fir/wood"'),
    ROW.replace('href="/fir/wood"', 'href="/login"'),
], ids=["empty-response", "gateway", "no-anchor", "non-repository", "foreign-host", "sign-in"])
def test_unrecognized_charts_produce_diagnostics(page):
    result, _ = scrape([page])
    assert result.status == "failure"
    assert not result.items and result.successful == 0
    assert "Trending" in result.failures["trending"]


def test_bad_charts_get_distinct_diagnostics_alongside_the_valid_chart():
    result, _ = scrape(
        [503, ROW, 404],
        {"since": "weekly", "language": "rust"},
        {"since": "monthly"},
        {"since": "weekly", "language": "go", "spoken_language": "en"},
    )
    assert result.status == "partial_failure"
    assert result.successful == 1
    assert [repo.title for repo in result.items] == ["fir/wood"]
    assert len(result.failures) == 2
    assert "503" in result.failures["trending:weekly:lang=rust"]
    assert "404" in result.failures["trending:weekly:lang=go:spoken=en"]


def test_language_path_is_escaped_and_spoken_language_is_a_query_parameter():
    result, urls = scrape([ROW], {"language": "C++", "spoken_language": "fr", "since": "weekly"})
    url, = urls
    assert url.raw_path.split(b"?")[0] == b"/trending/c%2B%2B"
    assert dict(url.params) == {"since": "weekly", "spoken_language_code": "fr"}
    assert result.items[0].metadata["trending_period"] == "weekly"


def test_unsupported_period_defaults_to_daily():
    result, urls = scrape([ROW], {"since": "yearly"})
    assert urls[0].params["since"] == "daily"
    assert result.items[0].metadata["trending_period"] == "daily"


def test_multiple_periods_share_one_daily_identity_when_combined():
    result, urls = scrape([ROW, ROW], {"since": "daily"}, {"since": "weekly"})
    assert len(urls) == 2
    assert result.successful == 2
    assert len({item.id for item in result.items}) == 1
    merged = merge_cross_source_duplicates(result.items)
    assert [repo.title for repo in merged] == ["fir/wood"]
