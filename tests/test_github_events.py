"""Acceptance tests for GitHub's public event stream."""

import asyncio
from datetime import datetime, timedelta, timezone

import httpx
import pytest

from src.models import GitHubSourceConfig
from src.scrapers.github import GitHubScraper


START = datetime(2025, 6, 1, tzinfo=timezone.utc)


def push(key, age=0, **data):
    return {
        "id": str(key),
        "type": "PushEvent",
        "actor": {"login": "ari"},
        "repo": {"name": "fir/wood"},
        "created_at": (START + timedelta(hours=1) - timedelta(hours=age)).isoformat(),
        "payload": {"ref": "refs/heads/docs", "head": "922b", **data},
    }


def timeline(*pages):
    visited = []

    def respond(request):
        assert request.url.path == "/users/ari/events/public"
        assert request.url.params["per_page"] == "100"
        page = int(request.url.params["page"])
        visited.append(page)
        events = pages[page - 1]
        if events is None:
            return httpx.Response(502)
        headers = {}
        if page < len(pages):
            following = request.url.copy_set_param("page", page + 1)
            headers["Link"] = f'<{following}>; rel="next"'
        return httpx.Response(200, headers=headers, json=events)

    async def read():
        user = GitHubSourceConfig(type="user_events", username="ari", profile="oss")
        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
            return await GitHubScraper([user], client).fetch(START)

    return asyncio.run(read()), visited


@pytest.mark.parametrize("detail", [{}, {"commits": []}])
def test_push_with_no_commit_details_identifies_the_branch(detail):
    result, _ = timeline([push(8, **detail)])
    item, = result.items
    assert "fir/wood" in item.title
    assert "docs" in item.title
    assert "0 commit" not in item.title.lower()
    assert not item.content
    assert item.profile == "oss"
    assert item.metadata["event_type"] == "PushEvent"


def test_two_commit_push_lists_messages_in_api_order():
    changes = [{"sha": "101a", "message": "Add plan"}, {"sha": "922b", "message": "Fix plan"}]
    result, _ = timeline([push(8, commits=changes)])
    item, = result.items
    assert "2 commit" in item.title and "fir/wood" in item.title
    assert item.content.splitlines() == ["Add plan", "Fix plan"]
    assert item.author == "ari"


@pytest.mark.parametrize(
    ("pages", "ids", "visited"),
    [
        ([[push(1)], [push(2)]], [1, 2], [1, 2]),
        ([[push(i)] for i in range(1, 6)], [1, 2, 3], [1, 2, 3]),
        ([[push(1, 3), push(2)], [push(3), push(4, 4)], [push(5)]], [2, 3, 5], [1, 2, 3]),
        ([[push(1)], [push(2, 5), push(3, 6)], [push(4)]], [1], [1, 2]),
    ],
    ids=["follow-link", "three-page-limit", "mixed-ages", "entirely-stale"],
)
def test_pagination_respects_the_window_and_request_limit(pages, ids, visited):
    result, calls = timeline(*pages)
    assert calls == visited
    assert result.status == "success"
    assert [item.id for item in result.items] == [f"github:event:{key}" for key in ids]


@pytest.mark.parametrize("completed", [0, 1, 2])
def test_page_error_keeps_every_preceding_event(completed):
    result, calls = timeline(*[[push(n)] for n in range(completed)], None)
    assert calls == list(range(1, completed + 2))
    assert result.status == ("partial_failure" if completed else "failure")
    assert "502" in result.failures["ari"]
    assert [item.id for item in result.items] == [f"github:event:{n}" for n in range(completed)]
