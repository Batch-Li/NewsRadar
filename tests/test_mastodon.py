"""Mastodon REST timelines with local and federated identities."""

import asyncio
from datetime import datetime, timezone
from unittest.mock import AsyncMock

import httpx
import pytest

from src.models import MastodonAccountConfig, MastodonConfig
from src.scrapers.mastodon import MastodonScraper


SINCE = datetime(2025, 1, 1, tzinfo=timezone.utc)
RECENT = "2025-01-08T14:10:00Z"
PAST = "2023-01-01T01:00:00Z"


def status(number="42", **fields):
    return {
        "id": number, "url": f"https://seas.test/@eel/{number}", "created_at": RECENT,
        "content": "<p>Low &amp; high tide.</p>", "language": "en",
        "account": {"acct": "eel", "display_name": "Eel D."},
        "favourites_count": 13, "reblogs_count": 4, "replies_count": 1, **fields,
    }


def collect(serve, **options):
    config = MastodonConfig(**{"enabled": True, "default_instance": "bay.test", **options})

    async def fetch():
        async with httpx.AsyncClient(transport=httpx.MockTransport(serve)) as client:
            return await MastodonScraper(config, client).fetch(SINCE)

    return asyncio.run(fetch())


@pytest.mark.parametrize(("acct", "instance", "resolved"), [
    ("@Eel@SEA.Test", None, ("Eel", "sea.test")),
    ("Eel", None, ("Eel", "bay.test")),
    ("@Eel", "https://PORT.test/", ("Eel", "port.test")),
    ("Eel@sea.test", "port.test", ("Eel@sea.test", "port.test")),
])
def test_federated_handle_is_retained_only_for_remote_lookup(acct, instance, resolved):
    config = MastodonAccountConfig(acct=acct, instance=instance)
    assert config.resolve("bay.test") == resolved


def test_merged_status_identity_includes_instance_and_route():
    urls = []

    def serve(request):
        urls.append(request.url)
        if request.url.path.endswith("/lookup"):
            return httpx.Response(200, json={"id": "212"})
        return httpx.Response(200, json=[status()])

    result = collect(serve, accounts=[{
        "acct": "@eel@seas.test", "instance": "https://bay.test/", "category": "coast",
        "profile": "local", "exclude_reblogs": False,
    }], hashtags=[
        {"tag": "#sea", "profile": "local", "local": True},
        {"tag": "sky", "profile": "world"},
        {"tag": "sea", "profile": "local", "instance": "delta.test"},
    ])
    assert result.successful == 4
    lookup, = [url for url in urls if url.path == "/api/v1/accounts/lookup"]
    assert lookup.host == "bay.test" and lookup.params["acct"] == "eel@seas.test"
    timeline, = [url for url in urls if url.path == "/api/v1/accounts/212/statuses"]
    assert timeline.params["exclude_replies"] == "true"
    assert timeline.params["exclude_reblogs"] == "false"
    assert any(u.path == "/api/v1/timelines/tag/sea" and u.params.get("local") == "true" for u in urls)
    account, other, remote = result.items
    assert account.id == other.id == "mastodon:status:bay.test/42"
    assert account.profile == "local" and account.metadata["category"] == "coast"
    assert "hashtag" not in account.metadata
    assert other.profile == "world" and other.metadata["hashtag"] == "sky"
    assert remote.id == "mastodon:status:delta.test/42"
    assert [account.metadata[k] for k in ("favourites", "reblogs", "replies")] == [13, 4, 1]


def test_account_filters_and_limit_accept_only_eligible_rows():
    rows = [
        None, {}, status(""), status(url="ftp://server.test/a"), status(created_at="bad"),
        status(created_at=PAST), status(content=""), status(language="fr"),
        status(in_reply_to_id="1"), status(reblog=status("6")), status(favourites_count=12),
        status("33"), status("34"),
    ]

    def serve(request):
        return httpx.Response(200, json={"id": 9} if "lookup" in request.url.path else rows)

    result = collect(serve, accounts=[{
        "acct": "eel", "language": "EN", "min_favourites": 13, "fetch_limit": 1,
    }])
    assert [i.id for i in result.items] == ["mastodon:status:bay.test/33"]


def test_spoiler_does_not_replace_title_and_poll_follows_link():
    entry = status(
        spoiler_text="Flood", card={"url": "https://delta.test/5", "title": "Depth"},
        poll={"options": [{"title": "High"}, None, {"title": "Low"}]},
    )
    result = collect(lambda _: httpx.Response(200, json=[entry]), hashtags=[{"tag": "tidal"}])
    item, = result.items
    assert item.author == "Eel D." and item.title == "Low & high tide."
    assert item.metadata["card_url"] == "https://delta.test/5"
    assert item.content == "CW: Flood\n\nLow & high tide.\n\nDepth\nhttps://delta.test/5\n\nHigh\nLow"


def test_recent_boost_of_old_post_uses_original_link_and_author():
    boosted = status("55", content="", account={"acct": "crane"}, reblog=status(created_at=PAST))
    result = collect(lambda _: httpx.Response(200, json=[boosted]), hashtags=[{"tag": "sea"}])
    item, = result.items
    assert item.id.endswith("/42") and str(item.url) == "https://seas.test/@eel/42"
    assert item.author == "Eel D." and item.metadata["acct"] == "eel"
    assert item.published_at.isoformat() == item.metadata["reposted_at"] == RECENT.replace("Z", "+00:00")
    assert item.metadata["original_published_at"] == PAST.replace("Z", "+00:00")


@pytest.mark.parametrize(("delay", "attempts"), [(4, 2), (61, 1)])
def test_rate_limit_is_retried_at_most_once(monkeypatch, delay, attempts):
    sleep = AsyncMock()
    monkeypatch.setattr(asyncio, "sleep", sleep)
    calls = []

    def serve(request):
        calls.append(request.url)
        return httpx.Response(429, headers={"Retry-After": str(delay)})

    result = collect(serve, hashtags=[{"tag": "sea"}])
    assert set(result.failures) == {"#sea@bay.test"}
    assert len(calls) == attempts and sleep.await_count == attempts - 1
    if attempts == 2:
        sleep.assert_awaited_once_with(delay)


def test_bad_lookup_and_timeline_are_isolated_from_successful_targets():
    def serve(request):
        return httpx.Response(200, json=[status()] if request.url.path.endswith("/sea") else {})

    result = collect(
        serve, accounts=[{"acct": "bad"}, {"acct": "@"}],
        hashtags=[{"tag": "#"}, {"tag": "sea"}, {"tag": "off", "enabled": False}, {"tag": "broken"}],
    )
    assert result.status == "partial_failure" and len(result.items) == result.successful == 1
    assert set(result.failures) == {"@bad@bay.test", "#broken@bay.test"}
    assert collect(serve, enabled=False, hashtags=[{"tag": "sea"}]).successful == 0
