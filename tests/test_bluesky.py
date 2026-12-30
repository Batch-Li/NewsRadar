"""AT Protocol responses for author feeds, search and quoted posts."""

import asyncio
from datetime import datetime, timezone
from unittest.mock import AsyncMock

import httpx
import pytest

from src.models import BlueskyConfig
from src.scrapers.bluesky import BlueskyScraper


SINCE = datetime(2025, 1, 1, tzinfo=timezone.utc)
NEW = "2025-01-02T11:00:00Z"
OLD = "2024-06-13T01:00:00Z"
AUTHOR = {"handle": "@heron.test"}
REPOST = {"$type": "app.bsky.feed.defs#reasonRepost", "indexedAt": NEW}


def post(key="c1", text="Spring migration", when=NEW, **fields):
    return {
        "uri": f"at://did:plc:bird/app.bsky.feed.post/{key}",
        "author": {"handle": "heron.test", "displayName": "Ardea"},
        "record": {"text": text, "createdAt": when},
        "likeCount": 10, "repostCount": 2, "replyCount": 1, **fields,
    }


def run(handler, **options):
    cfg = BlueskyConfig(**{"enabled": True, **options})

    async def fetch():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await BlueskyScraper(cfg, client).fetch(SINCE)

    return asyncio.run(fetch())


def feed(*entries):
    return httpx.Response(200, json={"feed": entries})


@pytest.mark.parametrize("base", [None, "https://view.test"])
def test_search_and_feed_route_the_same_uri_by_profile(base):
    urls = {}

    def serve(request):
        url = request.url
        if url.path.endswith("getAuthorFeed"):
            urls["account"] = url
            return feed({"post": post()})
        query = url.params["q"]
        urls[query] = url
        return httpx.Response(200, json={"posts": [post(text="Search result")]})

    result = run(
        serve, users=[dict(AUTHOR, fetch_limit=125)], profile="field",
        keywords=[{"query": "nest"}, {"query": "spring", "sort": "top", "lang": "en", "profile": "city"}],
        **({"api_base": base} if base else {}),
    )
    first, second = result.items
    assert first.id == second.id == "bluesky:post:did:plc:bird/app.bsky.feed.post/c1"
    assert first.profile == "field" and first.title == "Spring migration"
    assert second.profile == "city" and second.metadata["query"] == "spring"
    assert str(first.url) == "https://bsky.app/profile/heron.test/post/c1"
    assert first.author == "Ardea"
    assert [first.metadata[k] for k in ("likes", "reposts", "replies")] == [10, 2, 1]
    assert result.successful == 3
    author, search = urls["account"], urls["spring"]
    assert author.host == ("view.test" if base else "public.api.bsky.app")
    assert search.host == ("view.test" if base else "api.bsky.app")
    assert author.path == "/xrpc/app.bsky.feed.getAuthorFeed"
    assert search.path == "/xrpc/app.bsky.feed.searchPosts"
    assert author.params["actor"] == "heron.test" and author.params["limit"] == "100"
    assert author.params["filter"] == "posts_no_replies"
    assert search.params["lang"] == "en" and search.params["sort"] == "top"
    assert search.params["since"].startswith("2025-01-01T00:00:00")


def test_author_limit_applies_to_valid_matches():
    reply = post("reply")
    reply["record"]["reply"] = {"parent": {"uri": post()["uri"]}}
    entries = [
        None, {"post": None}, {"post": post(uri=None)}, {"post": post(text="")},
        {"post": post(when="bad")}, {"post": post(when=OLD)}, {"post": reply},
        {"post": post("boost"), "reason": REPOST}, {"post": post("low", likeCount=9)},
        {"post": post("pass")}, {"post": post("extra")},
    ]
    result = run(lambda _: feed(*entries), users=[dict(AUTHOR, min_likes=10, fetch_limit=1)])
    assert [item.id.split("/")[-1] for item in result.items] == ["pass"]


def test_repost_uses_time_of_redistribution():
    result = run(
        lambda _: feed(
            {"post": post("ancient", when=OLD), "reason": REPOST},
            {"post": post("new"), "reason": {**REPOST, "indexedAt": OLD}},
        ),
        users=[dict(AUTHOR, exclude_reposts=False)],
    )
    item, = result.items
    assert item.id.endswith("/ancient")
    assert item.published_at.isoformat() == item.metadata["reposted_at"] == NEW.replace("Z", "+00:00")
    assert item.metadata["original_published_at"] == OLD.replace("Z", "+00:00")


def test_facets_and_quoted_card_do_not_duplicate_links():
    lead = "See @heron.湿地.中国 for details."
    original = lead + " More" * 20 + " https://birds.test/list"
    card_url = "https://birds.test/map"
    links = ["https://birds.test/list", "https://birds.test/note", card_url,
             "https://birds.test/note", "file:///tmp/local"]
    entry = post(text=original, embed={
        "$type": "app.bsky.embed.recordWithMedia#view",
        "record": {"record": {"value": {"text": "Quoted counts"}}},
        "media": {"external": {"uri": card_url, "title": "Map", "description": "Deltas"}},
    })
    entry["record"]["facets"] = [
        {"features": [{"$type": "app.bsky.richtext.facet#link", "uri": uri}]} for uri in links
    ]
    result = run(lambda _: feed({"post": entry}), users=[AUTHOR])
    item, = result.items
    assert item.title == lead
    assert item.metadata["external_url"] == card_url
    assert item.content.startswith(original + "\nhttps://birds.test/note")
    assert item.content.endswith(f"Map\nDeltas\n{card_url}\n\nQuoted counts")
    assert all(item.content.count(url) == 1 for url in links[:3])
    assert "file:" not in item.content


@pytest.mark.parametrize(("delay", "attempts", "status"), [
    ("60", 2, "success"), ("61", 1, "failure"),
])
def test_single_retry_within_wait_budget(monkeypatch, delay, attempts, status):
    sleep = AsyncMock()
    monkeypatch.setattr(asyncio, "sleep", sleep)
    calls = []

    def serve(request):
        calls.append(request.url)
        if len(calls) == 1:
            return httpx.Response(429, headers={"Retry-After": delay})
        return feed({"post": post()})

    result = run(serve, users=[AUTHOR])
    assert len(calls) == attempts and result.status == status
    if attempts == 2:
        sleep.assert_awaited_once_with(60)
    else:
        sleep.assert_not_awaited()


def test_inactive_entries_and_bad_search_do_not_discard_valid_posts():
    def serve(request):
        if "q" in request.url.params:
            return httpx.Response(200, json={"posts": "missing"})
        return feed({"post": post()})

    result = run(serve, users=[AUTHOR, {"handle": "@"}, {"handle": "skip", "enabled": False}],
                 keywords=[{"query": " "}, {"query": "bad"}])
    assert result.status == "partial_failure" and len(result.items) == result.successful == 1
    assert set(result.failures) == {"search:bad"}
    assert run(serve, enabled=False, users=[AUTHOR]).successful == 0
