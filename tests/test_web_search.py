"""Verify the search boundary without issuing network requests."""

import asyncio
from unittest.mock import Mock

import pytest

from src.processing import tools


@pytest.fixture
def engine(monkeypatch):
    factory = Mock()
    monkeypatch.setattr(tools, "DDGS", factory)
    return factory


def search():
    return asyncio.run(tools.WebSearchTool().execute({"query": "lunar atlas"}))


def result(link):
    return {"href": link, "title": "Contours", "body": "Topography"}


PAGE = "https://atlas.example/moon?q=1#map"


@pytest.mark.parametrize(
    "link",
    ["/page", "//other.example/p", "data:text/html,a", "javascript:void(0)", "https:///p", "", None, 17],
)
def test_mixed_search_page_keeps_one_usable_result_and_stops(engine, link):
    engine.return_value.text.return_value = [
        result(link),
        {"title": "No URL"},
        result(f"  {PAGE}  "),
    ]
    assert search() == [{"title": "Contours", "url": PAGE, "text": "Topography"}]
    engine.return_value.text.assert_called_once()


@pytest.mark.parametrize(
    "pages, links",
    [
        ([[]], []),
        ([[result("../lost")], [result("http://atlas.example")]], ["http://atlas.example"]),
        ([[result("/a")], [result("/b")]], []),
        ([[result("/a")], TimeoutError("search expired")], []),
    ],
)
def test_recovery_is_limited_to_one_nonempty_unusable_page(engine, pages, links):
    engine.return_value.text.side_effect = pages
    assert [row["url"] for row in search()] == links
    assert engine.return_value.text.call_count == len(pages)


@pytest.mark.parametrize("elapsed", [3, 10, 12])
def test_deadline_applies_to_both_attempts(monkeypatch, engine, elapsed):
    now = 120

    def response(*args, **kwargs):
        nonlocal now
        now += elapsed
        return [result("/lost")]

    monkeypatch.setattr(tools, "monotonic", lambda: now)
    engine.return_value.text.side_effect = response
    assert tools._search_links("map", 10) == []
    budgets = [request.kwargs["timeout"] for request in engine.call_args_list]
    assert budgets == ([10, 7] if elapsed == 3 else [10])
