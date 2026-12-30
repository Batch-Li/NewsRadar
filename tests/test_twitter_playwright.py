"""Browser adapter contracts without a browser, service account or installed extra."""

import asyncio
import json
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.models import TwitterConfig
from src.scrapers import twitter_playwright as browser
from src.scrapers.base import FetchResult


START = datetime(2025, 1, 1, tzinfo=timezone.utc)
DATE = "Thu Jan 02 00:00:00 +0000 2025"


@pytest.fixture
def scraper(tmp_path):
    return browser.TwitterPlaywrightScraper(TwitterConfig(
        mode="playwright", users=["fox"], cookie_dir=str(tmp_path), category="city", profile="local",
    ))


@pytest.mark.parametrize("with_backup", [False, True])
def test_invalid_export_is_reported_by_position(tmp_path, scraper, with_backup):
    bad = tmp_path / "one.json"
    bad.write_text("[invalid", encoding="utf-8")
    files = [bad]
    if with_backup:
        good = tmp_path / "two.json"
        good.write_text(json.dumps([{
            "name": "example", "value": "synthetic", "domain": ".x.com", "path": "/",
        }]), encoding="utf-8")
        files.append(good)
        valid = browser._load_valid_cookie_sets(files, FetchResult())
        (position, cookies), = valid
        assert position == 1 and cookies[0]["value"] == "synthetic"

    result = FetchResult()
    post = {"tweet_id": "103", "text": "Rain", "datetime": START.isoformat()}
    engine = MagicMock()
    engine.return_value.__aenter__.return_value.chromium = AsyncMock()
    with (
        patch.object(browser, "async_playwright", engine, create=True),
        patch.object(browser, "Stealth", MagicMock(), create=True),
        patch.object(browser, "_get_proxy", return_value=""),
        patch.object(scraper, "_scrape_user", AsyncMock(return_value=[post])),
        patch("asyncio.sleep", new_callable=AsyncMock),
    ):
        asyncio.run(scraper._fetch_users(START, ["fox"], files, result))
    assert set(result.failures) == {"cookie_file_1"}
    if with_backup:
        assert result.status == "partial_failure"
        assert [item.id for item in result.items] == ["twitter:tweet:103"]
    else:
        engine.assert_not_called()
        assert result.status == "failure"


def test_browser_unavailable_is_a_source_error(scraper):
    with patch.object(browser, "async_playwright", None, create=True):
        result = asyncio.run(scraper.fetch(START))
    assert result.status == "failure" and "playwright" in result.failures


def tweet(number="221", text="Fish &amp; chips", **extra):
    return {
        "__typename": "Tweet", "rest_id": number,
        "legacy": {"created_at": DATE, "full_text": text, "id_str": number},
        **extra,
    }


def timeline(*tweets):
    entries = []
    for row in tweets:
        item = {"itemType": "TimelineTweet", "tweet_results": {"result": row}}
        entries.append({
            "entryId": "tweet-" + row["rest_id"],
            "content": {"entryType": "TimelineTimelineItem", "itemContent": item},
        })
    insert = {"type": "TimelineAddEntries", "entries": entries}
    stream = {"timeline": {"instructions": [insert]}}
    return {"data": {"user": {"result": {"timeline_v2": stream}}}}


class TimelinePage:
    """Emit a single GraphQL response on navigation or after a chosen scroll."""

    def __init__(self, payload, after):
        self.payload, self.after = payload, after
        self.scrolls = 0
        self.mouse = AsyncMock()
        self.route = AsyncMock()
        self.close = AsyncMock()

    def on(self, event, callback):
        if event == "response":
            self.deliver = callback

    async def goto(self, *args, **kwargs):
        await self.emit()

    async def emit(self):
        if self.payload is not None and self.scrolls == self.after:
            response = SimpleNamespace(
                url="https://x.com/i/api/graphql/fixture/UserTweets",
                status=200, json=AsyncMock(return_value=self.payload),
            )
            await self.deliver(response)

    async def evaluate(self, script):
        if "innerText" in script:
            return "Fox"
        if "scrollBy" in script:
            self.scrolls += 1
            if self.scrolls > 20:
                pytest.fail("Timeline did not stop scrolling")
            await self.emit()
        # A timeline with a pending page still has content below the fold.
        return self.payload is None or self.scrolls >= self.after


def scrape(scraper, payload, after=0):
    page = TimelinePage(payload, after)
    context = SimpleNamespace(new_page=AsyncMock(return_value=page))

    async def collect():
        loop = asyncio.get_running_loop()
        now = loop.time()

        async def advance(seconds):
            nonlocal now
            now += max(seconds, 3)

        with patch.object(loop, "time", lambda: now), patch("asyncio.sleep", advance):
            return await scraper._scrape_user(context, "fox", START)

    rows = asyncio.run(collect())
    page.close.assert_awaited_once()
    return rows


@pytest.mark.parametrize("after", [0, 2, 7])
def test_keep_late_posts_and_ignore_nested_quotes(scraper, after):
    quote = tweet("880", "Someone else's news")
    owner = tweet(quoted_status_result={"result": quote})
    rows = scrape(scraper, timeline(owner), after)
    row, = rows
    item = scraper._parse_tweet(row, "fox")
    assert item.id == "twitter:tweet:221" and item.author == "fox"
    assert str(item.url) == "https://x.com/fox/status/221"
    assert item.title == "@fox: Fish & chips" and item.content == "Fish & chips"
    assert item.metadata["category"] == "city" and item.profile == "local"


@pytest.mark.parametrize(("payload", "expected"), [
    (None, None), ({"errors": [{"message": "try again"}]}, None), (timeline(), []),
])
def test_empty_timeline_vs_unavailable_response(scraper, payload, expected):
    assert scrape(scraper, payload) == expected


def test_long_note_and_repost_preserve_unabridged_text(scraper):
    original = tweet("501", "First…", note_tweet={
        "note_tweet_results": {"result": {"text": "First and last sentence."}},
    })
    repost = tweet("602", "RT @fox: First…")
    repost["legacy"]["retweeted_status_result"] = {"result": original}
    assert browser._full_text(original) == "First and last sentence."
    row, = scrape(scraper, timeline(repost))
    assert row["tweet_id"] == "602"
    assert row["text"] == "RT @fox: First and last sentence."
