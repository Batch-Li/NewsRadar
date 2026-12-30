"""Exercise asynchronous lookup deadlines without contacting a search service."""

import asyncio
from threading import Event
from unittest.mock import Mock

import pytest

from src.processing import tools


@pytest.mark.parametrize(
    "setting,seconds",
    [("invalid", 60.0), ("", 60.0), ("0", 0.1), ("-4", 0.1), ("2.75", 2.75)],
)
def test_timeout_passed_to_search_worker(monkeypatch, setting, seconds):
    worker = Mock(return_value=[{"href": "https://observatory.test/", "title": "Orbit", "body": "Transit"}])
    monkeypatch.setattr(tools, "_search_links", worker)
    monkeypatch.setenv("NEWSRADAR_WEB_SEARCH_TIMEOUT", setting)
    actual = asyncio.run(tools.WebSearchTool().execute({"query": "  transit  "}))
    worker.assert_called_once_with("transit", seconds)
    assert actual == [{"url": "https://observatory.test/", "title": "Orbit", "text": "Transit"}]


def test_stalled_worker_can_finish_after_tool_returns(monkeypatch):
    entered, release, done = Event(), Event(), Event()

    def lookup(query, timeout):
        entered.set()
        release.wait(3)
        done.set()
        return [{"title": "Late", "href": "https://late.test/"}]

    async def check():
        try:
            outcome = await asyncio.wait_for(
                tools.WebSearchTool().execute({"query": "orbit"}), timeout=1.5
            )
            assert entered.is_set() and not done.is_set()
            assert outcome == []
        finally:
            release.set()

    monkeypatch.setenv("NEWSRADAR_WEB_SEARCH_TIMEOUT", "0.15")
    monkeypatch.setattr(tools, "_search_links", lookup)
    asyncio.run(check())
    assert done.is_set()


@pytest.mark.parametrize("arguments", [{}, {"query": []}, {"query": "\t"}])
def test_refuse_queries_without_text(arguments):
    with pytest.raises(ValueError, match="query"):
        tools.WebSearchTool.validate_arguments(arguments)
