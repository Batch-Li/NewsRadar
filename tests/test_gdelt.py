"""Offline contract for GDELT DOC search and its single rate-limit retry."""

import asyncio
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, patch

import httpx
import pytest

from src.models import GDELTConfig, SourceType
from src.scrapers.gdelt import GDELTScraper


ARTICLE = {
    "title": "Rail hub opens",
    "url": "https://dispatch.example/rail",
    "seendate": "20250301T093100Z",
    "domain": "dispatch.example",
    "language": "Italian",
    "sourcecountry": "Italy",
}
START = datetime(2025, 3, 1, 10, 30, tzinfo=timezone(timedelta(hours=1)))


def search(*responses, **options):
    settings = {"query": "rail network", "enabled": True, **options}
    config = GDELTConfig(**settings)
    requests = []

    def server(request):
        requests.append(request)
        response = responses[len(requests) - 1]
        return response if isinstance(response, httpx.Response) else httpx.Response(200, json=response)

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(server)) as client:
            return await GDELTScraper(config, client).fetch(START)

    with patch("asyncio.sleep", new_callable=AsyncMock) as sleep:
        result = asyncio.run(run())
    return result, [request.url.params for request in requests], sleep


def test_absolute_window_uses_utc_doc_parameters():
    _, requests, _ = search({}, max_records=26)
    params, = requests
    assert params["startdatetime"] == "20250301093000"
    assert datetime.strptime(params["enddatetime"], "%Y%m%d%H%M%S").year >= 2025
    assert "timespan" not in params
    assert params["maxrecords"] == "26"
    assert (params["mode"], params["sort"], params["format"]) == ("ArtList", "datedesc", "json")


def test_explicit_span_excludes_both_absolute_bounds():
    _, requests, _ = search({}, timespan="12h")
    params, = requests
    assert params["timespan"] == "12h"
    assert not {"startdatetime", "enddatetime"}.intersection(params)


def test_geographical_constraints_are_part_of_the_query():
    _, requests, _ = search({}, language="Italian", country="IT")
    assert requests[0]["query"] == "rail network sourcelang:Italian sourcecountry:IT"


def test_article_preserves_identity_publisher_and_profile():
    result, _, _ = search({"articles": [ARTICLE]}, profile=["mobility"], category="transport")
    assert result.status == "success"
    article, = result.items
    assert article.source_type == SourceType.GDELT
    assert article.id == "gdelt:article:20250301T093100Z::https://dispatch.example/rail"
    assert article.title == ARTICLE["title"] and str(article.url) == ARTICLE["url"]
    assert article.author == "dispatch.example"
    assert article.published_at == datetime(2025, 3, 1, 9, 31, tzinfo=timezone.utc)
    assert article.profile == ["mobility"]
    expected = {
        "domain": "dispatch.example", "category": "transport", "language": "Italian",
        "sourcecountry": "Italy", "query": "rail network",
    }
    assert expected.items() <= article.metadata.items()


@pytest.mark.parametrize("options", [{"enabled": False}, {"query": "\t  "}])
def test_inactive_query_never_contacts_the_server(options):
    result, queries, _ = search(**options)
    assert not queries and not result.items and not result.failures


@pytest.mark.parametrize("payload", [{}, {"articles": []}])
def test_no_matches_is_a_completed_search(payload):
    result, _, _ = search(payload)
    assert result.status == "empty" and result.successful == 1
    assert not result.items and not result.failures


@pytest.mark.parametrize("bad", [
    {"title": None}, {"url": "no host"}, {"seendate": "recent"},
    {"title": ["unexpected"]}, {"url": 17}, {"seendate": {}}, {"domain": 23},
])
def test_invalid_record_isolated_from_a_valid_sibling(bad):
    result, _, _ = search({"articles": [{**ARTICLE, **bad}, ARTICLE]})
    assert result.status == "success"
    assert [item.title for item in result.items] == [ARTICLE["title"]]


def test_plain_text_query_diagnostic_reaches_the_caller():
    result, _, _ = search(httpx.Response(200, text="Query phrase exceeds search limit"))
    assert result.status == "failure" and not result.items
    assert "Query phrase exceeds search limit" in result.failures["articles"]


@pytest.mark.parametrize(
    ("codes", "delay", "outcome"),
    [
        ([429, 200], 6, "success"),
        ([429, 429], 6, "failure"),
        ([429], 61, "failure"),
        ([503], 5, "failure"),
    ],
)
def test_retry_budget_and_error_reporting(codes, delay, outcome):
    responses = [
        httpx.Response(code, headers={"Retry-After": str(delay)}, json={"articles": [ARTICLE]})
        for code in codes
    ]
    result, queries, sleep = search(*responses)
    assert len(queries) == len(codes)
    if len(codes) == 2:
        sleep.assert_awaited_once_with(delay)
        assert queries[0] == queries[1]
    else:
        sleep.assert_not_awaited()
    assert result.status == outcome
    if outcome == "failure":
        assert not result.items and str(codes[-1]) in result.failures["articles"]
    else:
        assert result.items[0].title == ARTICLE["title"]
