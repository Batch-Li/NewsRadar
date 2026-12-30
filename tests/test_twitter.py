"""Apify discovery, polling and selective enrichment against a local transport."""

import asyncio
import json
from datetime import datetime, timezone
from unittest.mock import AsyncMock, patch

import httpx
import pytest

from src.models import Comment, SourceType, TwitterConfig
from src.scrapers import twitter
from src.scrapers.twitter import TwitterScraper, expand_twitter_discussions
from src.scrapers.twitter_playwright import TwitterPlaywrightScraper


START = datetime(2025, 1, 1, tzinfo=timezone.utc)
STAMP = "2025-01-02T00:00:00Z"
ENV_NAME = "NEWSRADAR_TEST_ACTOR"
DUMMY = "synthetic-actor-value"


def config(**changes):
    return TwitterConfig(apify_token_env=ENV_NAME, profile="city", category="trips", **changes)


def row(key="220", **changes):
    return {
        "id": key, "text": "Hill &amp; coast", "created_at": STAMP,
        "user": {"username": "phoenix", "name": "Bird"}, "reply_count": 4,
        "favorite_count": 21, "retweet_count": 9, "view_count": 900, **changes,
    }


class Actor:
    def __init__(self, rows=(), status="SUCCEEDED", refuse=()):
        self.rows = list(rows)
        self.status = status
        self.refuse = refuse
        self.payloads = []
        self.downloads = 0

    def __call__(self, request):
        if request.method == "POST":
            payload = json.loads(request.content)
            self.payloads.append(payload)
            if payload["source_mode"] in self.refuse:
                return httpx.Response(503)
            return httpx.Response(201, json={"data": {"id": "run", "defaultDatasetId": "posts"}})
        if request.url.path.endswith("/actor-runs/run"):
            return httpx.Response(200, json={"data": {"status": self.status}})
        if request.url.path.endswith("/datasets/posts/items"):
            self.downloads += 1
            return httpx.Response(200, json=self.rows)
        pytest.fail(f"Unexpected actor path {request.url.path}")

    def run(self, cfg, *, replies_to=None):
        async def collect():
            async with httpx.AsyncClient(transport=httpx.MockTransport(self)) as client:
                scraper = TwitterScraper(cfg, client)
                if replies_to is not None:
                    return await scraper.fetch_replies_for_item(replies_to)
                return await scraper.fetch(START)

        return asyncio.run(collect())


@pytest.fixture(autouse=True)
def synthetic_token(monkeypatch):
    monkeypatch.setenv(ENV_NAME, DUMMY)


@pytest.fixture
def item():
    return TwitterScraper(config(), None)._parse_item(row(conversation_id="88"), START)


@pytest.mark.parametrize(("settings", "expected"), [
    ({"enabled": False, "users": ["phoenix"]}, "empty"),
    ({"keywords": ["  "]}, "empty"), ({}, "empty"),
    ({"users": ["phoenix"]}, "failure"), ({"keywords": ["port"]}, "failure"),
])
def test_inactive_and_missing_configuration_make_no_calls(monkeypatch, settings, expected):
    monkeypatch.delenv(ENV_NAME)
    actor = Actor()
    result = actor.run(config(**settings))
    assert not actor.payloads and result.status == expected
    if expected == "failure":
        assert ENV_NAME in result.failures["credentials"]


@pytest.mark.parametrize(("limit", "sent"), [(1, 100), (135, 135)])
def test_one_profile_batch_and_one_run_per_nonempty_search(limit, sent):
    actor = Actor([row(), row("111", created_at="2024-12-01T00:00:00Z"), {"noResults": True}])
    result = actor.run(config(users=["phoenix", "crane"], keywords=["harbor", "", "coast"], fetch_limit=limit))
    assert actor.downloads == result.successful == 3
    profiles, = [p for p in actor.payloads if p["source_mode"] == "profiles"]
    assert profiles["profile_urls"] == ["phoenix", "crane"]
    assert {p["search_query"] for p in actor.payloads if p["source_mode"] == "search"} == {"harbor", "coast"}
    assert all(p["max_items"] == sent for p in actor.payloads)
    item, = result.items
    assert item.id == "twitter:tweet:220"
    assert (item.author, item.title, item.content) == ("Bird", "@phoenix: Hill & coast", "Hill & coast")
    assert item.profile == "city" and item.metadata["category"] == "trips"
    assert item.metadata["screen_name"] == "phoenix" and item.metadata["conversation_id"] == "220"
    assert [item.metadata[k] for k in ("favorite_count", "retweet_count", "reply_count", "view_count")] == [21, 9, 4, 900]


@pytest.mark.parametrize("date", ["Thu Jan 02 00:00:00 +0000 2025", STAMP])
def test_date_formats_and_missing_permalink(date):
    actor = Actor([row(712, created_at=date), row("2", created_at="never"), row("3", text="")])
    item, = actor.run(config(keywords=["coast"])).items
    assert item.published_at == START.replace(day=2)
    assert str(item.url) == "https://twitter.com/phoenix/status/712"


def test_search_miss_and_browser_search_limitation(tmp_path):
    assert Actor([{"noResults": True}]).run(config(keywords=["empty"])).status == "empty"
    browser = TwitterPlaywrightScraper(config(mode="playwright", keywords=["empty"], cookie_dir=str(tmp_path)))
    result = asyncio.run(browser.fetch(START))
    assert "keywords" in result.failures and not result.items


@pytest.mark.parametrize("status", ["ABORTED", "FAILED", "TIMED-OUT"])
def test_terminal_run_errors_prevent_download(status):
    actor = Actor(status=status)
    result = actor.run(config(users=["fox"]))
    assert set(result.failures) == {"profiles"} and actor.downloads == 0


@pytest.mark.parametrize("failed", ["profiles", "search"])
def test_start_failure_does_not_cancel_other_discovery(failed):
    actor = Actor([row()], refuse={failed})
    result = actor.run(config(users=["fox"], keywords=["flight"]))
    assert result.status == "partial_failure" and len(result.items) == actor.downloads == 1
    assert set(result.failures) == ({"profiles"} if failed == "profiles" else {"search:flight"})


def test_poll_budget_interrupts_a_stalled_transport(monkeypatch):
    monkeypatch.setattr(twitter, "_MAX_WAIT", 0.025)
    cancelled = []

    async def hang(request):
        try:
            await asyncio.Event().wait()
        finally:
            cancelled.append(True)

    async def poll():
        async with httpx.AsyncClient(transport=httpx.MockTransport(hang)) as client:
            return await asyncio.wait_for(TwitterScraper(config(), client)._wait_for_run(DUMMY, "run"), 1)

    assert asyncio.run(poll()) is False
    assert cancelled == [True]


def test_http_time_counts_toward_poll_deadline_and_warning_is_safe(monkeypatch, caplog):
    monkeypatch.setattr(twitter, "_MAX_WAIT", 0.03)
    monkeypatch.setattr(twitter, "_POLL_INTERVAL", 0.01)
    attempts = []

    async def failing(request):
        attempts.append(True)
        await asyncio.sleep(0.018)
        raise httpx.ConnectError(f"simulated error for {request.url}")

    async def poll():
        async with httpx.AsyncClient(transport=httpx.MockTransport(failing)) as client:
            return await TwitterScraper(config(), client)._wait_for_run(DUMMY, "run")

    assert asyncio.run(poll()) is False
    assert 1 <= len(attempts) <= 2 and caplog.records
    assert DUMMY not in caplog.text


def test_reply_search_filters_self_by_handle_and_orders_by_likes(item):
    rows = [
        row("220", favorite_count=90, user={"username": "else"}),
        row("221", favorite_count=99, user={"username": "phoenix", "name": "Changed"}),
        row("222", favorite_count=1, user={"username": "low"}),
        row("223", favorite_count=3, user={"username": "finch", "name": "Bird"}),
        row("224", favorite_count=6, text="a" * 320, user={"username": "crane"}),
    ]
    actor = Actor(rows)
    replies = actor.run(config(fetch_reply_text=True, reply_min_likes=3), replies_to=item)
    assert actor.payloads[0]["search_query"] == "conversation_id:88"
    assert [(c.author, c.score) for c in replies] == [("crane", 6), ("finch", 3)]
    assert replies[0].text == "a" * 280
    assert replies[1].text == "Hill & coast" and replies[1].replies == 4
    assert all(isinstance(c, Comment) and c.source_type == SourceType.TWITTER for c in replies)


def test_no_reply_search_without_opt_in_or_conversation(item):
    actor = Actor()
    assert actor.run(config(), replies_to=item) == []
    assert actor.run(config(fetch_reply_text=True), replies_to=item.model_copy(update={"metadata": {}})) == []
    assert not actor.payloads


def test_append_is_idempotent_and_preserves_source_and_author(item):
    original = item.content
    first = Comment(text="pier", author="fox", source_type="twitter", score=1)
    other = [first.model_copy(update={"author": "eel"}), first.model_copy(update={"source_type": SourceType.REDDIT})]
    item.comments.append(first)
    assert not TwitterScraper.append_discussion_content(item, [])
    assert TwitterScraper.append_discussion_content(item, [first.model_copy(update={"score": 2}), *other])
    assert not TwitterScraper.append_discussion_content(item, other)
    assert item.comments == [first, *other] and item.content == original


def test_expansion_budget_counts_attempts_and_reports_only_changed_items(item):
    items = [item.model_copy(deep=True, update={"id": f"twitter:tweet:{n}", "title": "[east]"}) for n in range(3)]
    messages = []
    reply = Comment(text="Wind", source_type="twitter")
    with patch.object(TwitterScraper, "fetch_replies_for_item", AsyncMock(side_effect=[[], [reply]])) as query:
        changed = asyncio.run(expand_twitter_discussions(
            items, config(fetch_reply_text=True, max_tweets_to_expand=2),
            icons={"discussion": "+"}, log=messages.append,
        ))
    assert query.await_count == 2 and changed == [items[1]]
    assert items[1].comments == [reply] and any(r"\[east]" in message for message in messages)


@pytest.mark.parametrize("cfg", [None, config(), config(mode="playwright", fetch_reply_text=True)])
def test_no_expansion_for_unavailable_modes(item, cfg):
    with patch.object(TwitterScraper, "fetch_replies_for_item") as query:
        assert asyncio.run(expand_twitter_discussions([item], cfg, icons={"discussion": "+"})) == []
    query.assert_not_awaited()
