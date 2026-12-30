"""Fetch outcomes from individual HTTP responses through to the command summary."""

import asyncio
from datetime import datetime, timezone
from io import StringIO
from unittest.mock import AsyncMock, Mock, patch

import httpx
import pytest
from rich.console import Console

from src.cli.icons import get_icons
from src.models import SOURCE_REGISTRY, Config, ContentItem, SourceType
from src.orchestrator import NewsRadarOrchestrator
from src.scrapers.base import FetchResult
from src.scrapers.collector import FetchReport, SourceCollector, SourceFetchOutcome
from src.scrapers.openbb import OpenBBScraper


START = datetime(2025, 5, 1, tzinfo=timezone.utc)
EMPTY_RSS = '<rss version="2.0"><channel><title>Bulletin</title></channel></rss>'
TARGETS = {
    "github": [{"type": "user_events", "username": "kai"}],
    "hackernews": {"enabled": True},
    "rss": [{"name": "Local", "url": "https://press.example/local"}],
    "reddit": {"subreddits": [{"subreddit": "trains"}]},
    "telegram": {"channels": [{"channel": "trains"}]},
    "bluesky": {"enabled": True, "users": [{"handle": "rail.example"}]},
    "mastodon": {"enabled": True, "hashtags": [{"tag": "trains"}]},
    "gdelt": {"enabled": True, "query": "local rail"},
    "google_news": {"enabled": True, "query": "local rail"},
}


def settings(**sources):
    return Config(
        ai={"provider": "openai", "model": "offline", "api_key_env": "UNUSED_TEST_KEY"},
        sources={"hackernews": {"enabled": False}, **sources},
    )


def article(key):
    return ContentItem(
        source_type=SourceType.RSS, id=key, url="https://press.example/train",
        title="New rail line", published_at=START,
    )


@pytest.fixture
def console():
    return Console(file=StringIO(), color_system=None, width=180)


def collect(console, **sources):
    return SourceCollector(settings(**sources), console, get_icons("ascii"))


def fetch_http(console, respond, **sources):
    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
            collector = collect(console, **sources)
            (name, scraper), = list(collector._scrapers(client))
            return await collector.fetch_source(name, scraper, START)

    return asyncio.run(run())


@pytest.mark.parametrize(("mode", "twitter"), [
    ("apify", "TwitterScraper"), ("playwright", "TwitterPlaywrightScraper"),
])
def test_registry_creates_one_scraper_for_each_configured_family(console, mode, twitter):
    charts = ["weibo", "zhihu", "bilibili", "douyin", "baidu", "toutiao"]
    sources = {
        **TARGETS,
        **{key: {"enabled": True} for key in charts},
        "twitter": {"mode": mode, "users": ["rail"]},
        "openbb": {"watchlists": [{"name": "Transport", "symbols": ["RAIL"]}]},
    }
    assert set(sources) == set(SOURCE_REGISTRY)
    with patch.object(OpenBBScraper, "_try_import_obb", return_value=Mock()):
        registered = list(collect(console, **sources)._scrapers(Mock(spec=httpx.AsyncClient)))
    assert len({label for label, _ in registered}) == len(sources)
    assert [type(scraper).__name__ for _, scraper in registered] == [
        *(["ChinaTrendsScraper"] * len(charts)),
        "GitHubScraper", "HackerNewsScraper", "RSSScraper", "RedditScraper", "TelegramScraper",
        twitter, "BlueskyScraper", "MastodonScraper", "OpenBBScraper", "GDELTScraper",
        "GoogleNewsScraper",
    ]


def test_sole_enabled_target_can_fail_without_inactive_sources_in_the_totals(console):
    collector = collect(
        console,
        rss=TARGETS["rss"],
        github=[{"type": "trending", "enabled": False}],
        bluesky={"enabled": True, "users": []},
        openbb={"enabled": True, "watchlists": []},
    )
    with patch.object(httpx.AsyncClient, "send", side_effect=httpx.ConnectError("offline")):
        report = asyncio.run(collector.fetch(START))
    assert report.all_failed and report.status == "failure"
    assert report.to_dict()["attempted"] == report.failed_count == 1
    assert report.sources_with_errors == ["RSS Feeds"]
    assert "offline" in report.failure_message()


@pytest.mark.parametrize("obsolete", [False, True])
def test_no_active_targets_is_distinct_from_no_matches(console, obsolete):
    collector = collect(console, ossinsight={"enabled": obsolete})
    report = asyncio.run(collector.fetch(START))
    assert report.status == "not_attempted" and not report.all_failed
    assert not report.outcomes and report.to_dict()["attempted"] == 0
    assert ("sources.ossinsight" in console.file.getvalue()) is obsolete


def test_requests_overlap_on_one_client_but_report_uses_registration_order(console, monkeypatch):
    collector = collect(console, rss=TARGETS["rss"], hackernews=TARGETS["hackernews"])
    clients = []
    completed = []

    async def run():
        ready = asyncio.Event()

        async def respond(client, request, **kwargs):
            clients.append(client)
            if request.url.host == "hacker-news.firebaseio.com":
                await ready.wait()
                completed.append("HN")
                return httpx.Response(200, request=request, json=[])
            ready.set()
            completed.append("RSS")
            return httpx.Response(200, request=request, text=EMPTY_RSS)

        monkeypatch.setattr(httpx.AsyncClient, "send", respond)
        return await asyncio.wait_for(collector.fetch(START), timeout=3)

    report = asyncio.run(run())
    assert completed == ["RSS", "HN"]
    assert clients[0] is clients[1] and clients[0].is_closed
    assert [entry.source_name for entry in report.outcomes] == ["Hacker News", "RSS Feeds"]
    assert report.status == "success"


def test_successful_empty_fetches_have_separate_counters(console):
    collector = collect(console)
    empty = Mock(fetch=AsyncMock(return_value=FetchResult(successful=1)))
    with patch.object(collector, "_scrapers", return_value=[("A", empty), ("B", empty)]):
        report = asyncio.run(collector.fetch(START))
    summary = report.to_dict()
    assert report.status == "success" and not report.all_failed
    assert summary["attempted"] == summary["successful"] == summary["empty"] == 2
    assert summary["failed"] == summary["item_count"] == 0
    assert not report.sources_with_errors


def test_partial_results_report_both_provider_and_endpoint_errors(console):
    collector = collect(console)
    item = article("one")
    partial = FetchResult(items=[item], successful=1, failures={"timings": "503"})
    sources = [
        ("East", Mock(fetch=AsyncMock(return_value=partial))),
        ("West", Mock(fetch=AsyncMock(side_effect=RuntimeError("busy")))),
    ]
    with patch.object(collector, "_scrapers", return_value=sources):
        report = asyncio.run(collector.fetch(START))
    assert report.items == [item] and report.total_fetched == 1
    assert report.status == "partial_failure" and not report.all_failed
    assert report.sources_with_errors == ["East", "West"]
    data = report.to_dict()
    assert data["partial_failure"] == 1
    assert data["sources"][0]["failures"] == {"timings": "503"}
    assert "busy" in data["sources"][1]["error"]


def test_console_does_not_interpret_provider_text_as_markup(console):
    source = Mock(fetch=AsyncMock(side_effect=RuntimeError("missing [bold]value[/bold]")))
    result = asyncio.run(collect(console).fetch_source("[red]station[/red]", source, START))
    output = console.file.getvalue()
    assert result.status == "failure"
    assert "[red]station[/red]" in output and "[bold]value[/bold]" in output


def test_legacy_fetch_interface_returns_unmerged_items(console):
    items = [article("first"), article("second")]
    report = FetchReport([SourceFetchOutcome("Local", "success", items=items)])
    runner = NewsRadarOrchestrator(settings(), Mock(), console)
    with patch.object(SourceCollector, "fetch", return_value=report) as request:
        assert asyncio.run(runner.fetch_all_sources(START)) == items
    request.assert_awaited_once_with(START)


@pytest.mark.parametrize(("outcomes", "summary"), [
    ([], "No active sources"),
    ([SourceFetchOutcome("A", "empty")], "No new content found"),
    ([SourceFetchOutcome("A", "empty"), SourceFetchOutcome("B", "failure", error="busy")],
     "errors: B"),
])
def test_empty_run_distinguishes_configuration_success_and_source_warnings(console, outcomes, summary):
    runner = NewsRadarOrchestrator(settings(), Mock(), console)
    with patch.object(SourceCollector, "fetch", return_value=FetchReport(outcomes)), \
            patch.object(runner, "analyze_items") as analyze:
        asyncio.run(runner.run(force_hours=1))
    analyze.assert_not_awaited()
    text = console.file.getvalue()
    assert summary in text
    assert ("completed with warnings" in text) is (len(outcomes) != 1)


def test_native_run_propagates_complete_failure_with_source_context(console):
    errors = [SourceFetchOutcome(name, "failure", error="offline") for name in ("North", "West")]
    runner = NewsRadarOrchestrator(settings(), Mock(), console)
    with patch.object(SourceCollector, "fetch", return_value=FetchReport(errors)), \
            pytest.raises(RuntimeError) as exc:
        asyncio.run(runner.run(force_hours=1))
    assert all(part in str(exc.value) for part in ("North", "West", "offline"))
    assert "NewsRadar failed" in console.file.getvalue()


def test_collection_summary_preserves_the_count_before_merging(console):
    outcomes = [SourceFetchOutcome(k, "success", items=[article(k)]) for k in ("North", "West")]
    runner = NewsRadarOrchestrator(settings(), Mock(), console)
    with patch.object(SourceCollector, "fetch", return_value=FetchReport(outcomes)), \
            patch.object(runner, "analyze_items", return_value=[]) as analyze:
        asyncio.run(runner.run(force_hours=1))
    assert len(analyze.await_args.args[0]) == 1
    assert "2 fetched, 1 after merging" in console.file.getvalue()


@pytest.mark.parametrize(("family", "empty"), [
    ("github", []),
    ("hackernews", []),
    ("rss", EMPTY_RSS),
    ("reddit", {"data": {"children": []}}),
    ("telegram", "<html><body></body></html>"),
    ("bluesky", {"feed": []}),
    ("mastodon", []),
    ("gdelt", {"articles": []}),
    ("google_news", EMPTY_RSS),
])
@pytest.mark.parametrize("code", [200, 503])
def test_http_status_distinguishes_empty_feed_from_outage(console, family, empty, code):
    requests = []

    def endpoint(request):
        requests.append(request.url.host)
        body = {"text": empty} if isinstance(empty, str) else {"json": empty}
        return httpx.Response(code, **body)

    outcome = fetch_http(console, endpoint, **{family: TARGETS[family]})
    assert requests and outcome.items == []
    if code == 200:
        assert outcome.status == "empty" and not outcome.error and not outcome.failures
    else:
        assert outcome.status == "failure" and outcome.failures
        assert "503" in outcome.error


@pytest.mark.parametrize("failed_first", [True, False])
def test_feed_failure_preserves_unrelated_stories_regardless_of_order(console, failed_first):
    feeds = TARGETS["rss"] + [{"name": "National", "url": "https://press.example/national"}]
    if failed_first:
        feeds.reverse()

    def respond(request):
        if request.url.path == "/national":
            return httpx.Response(502)
        return httpx.Response(200, text="""
          <rss version="2.0"><channel><item>
            <title>Rail service</title><link>https://press.example/service</link>
            <pubDate>Thu, 01 May 2025 11:30:00 GMT</pubDate>
          </item></channel></rss>""")

    result = fetch_http(console, respond, rss=feeds)
    assert result.status == "partial_failure"
    assert [item.title for item in result.items] == ["Rail service"]
    assert "502" in result.failures["National"]
    assert "National" in result.error


def test_hacker_news_isolates_an_individual_story_http_error(console):
    def respond(request):
        if request.url.path.endswith("topstories.json"):
            return httpx.Response(200, json=[51, 52])
        if request.url.path.endswith("51.json"):
            return httpx.Response(502)
        return httpx.Response(200, json={
            "type": "story", "id": 52, "title": "Cargo", "by": "lee",
            "score": 143, "time": int(START.timestamp()) + 120,
        })

    outcome = fetch_http(console, respond, hackernews=TARGETS["hackernews"])
    assert outcome.status == "partial_failure"
    assert "502" in outcome.failures["story:51"]
    assert [item.id for item in outcome.items] == ["hackernews:story:52"]
