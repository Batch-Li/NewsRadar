"""OpenBB news and SEC filings with an in-memory SDK boundary."""

import asyncio
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import Mock, call

import pytest

from src.models import OpenBBConfig, OpenBBWatchlist, SourceType
from src.scrapers.openbb import OpenBBScraper


START = datetime(2025, 4, 3, 10, tzinfo=timezone.utc)
NEWS_URL = "https://press.example/supply"
FILING_URL = "https://filings.example/report"


def watch(name="Logistics", **changes):
    return OpenBBWatchlist(**{
        "name": name,
        "symbols": ["CARGO", "RAIL"],
        "fetch_limit": 8,
        "provider": "benzinga",
        "profile": "industry",
        "category": "transport",
        **changes,
    })


def news(**changes):
    return SimpleNamespace(**{
        "url": NEWS_URL,
        "title": "Orders rise",
        "body": "Rail deliveries increased.",
        "author": "Jo",
        "symbols": "rail, port, RAIL",
        "date": START + timedelta(hours=1),
        **changes,
    })


def filing(**changes):
    return SimpleNamespace(**{
        "report_url": FILING_URL,
        "filing_date": date(2025, 4, 3),
        "report_type": "10-Q",
        "report_date": date(2025, 3, 31),
        "primary_doc_description": "Quarterly statement",
        "items": "Inventory",
        **changes,
    })


def rows(*values):
    return SimpleNamespace(results=list(values))


@pytest.fixture
def sdk(monkeypatch):
    company = Mock(return_value=rows(news()))
    filings = Mock(return_value=rows(filing()))
    provider = SimpleNamespace(
        news=SimpleNamespace(company=company),
        equity=SimpleNamespace(fundamental=SimpleNamespace(filings=filings)),
    )
    monkeypatch.setattr(OpenBBScraper, "_try_import_obb", staticmethod(lambda: provider))
    return company, filings


def read(*lists, **flags):
    config = OpenBBConfig(watchlists=list(lists), **flags)
    return asyncio.run(OpenBBScraper(config, None).fetch(START))


def test_missing_extra_is_reported_with_installation_context(monkeypatch):
    monkeypatch.setattr(OpenBBScraper, "_try_import_obb", staticmethod(lambda: None))
    result = read(watch())
    assert result.status == "failure"
    assert "openbb" in result.failures["openbb"].lower() and not result.items


@pytest.mark.parametrize(("target", "active"), [
    (watch(), False),
    (watch(enabled=False), True),
    (watch(symbols=[]), True),
])
def test_disabled_or_empty_targets_do_not_use_either_endpoint(sdk, target, active):
    result = read(target, enabled=active, fetch_filings=True)
    assert not result.items and not result.failures
    for endpoint in sdk:
        endpoint.assert_not_called()


def test_company_news_uses_one_call_per_watchlist_and_filings_are_opt_in(sdk):
    company, filings = sdk
    read(watch())
    company.assert_called_once_with(symbol="CARGO,RAIL", limit=8, provider="benzinga")
    filings.assert_not_called()


@pytest.mark.parametrize("published", [
    START + timedelta(hours=1),
    "2025-04-03T11:00:00Z",
    "2025-04-03T13:00:00+02:00",
])
def test_news_row_maps_to_a_routed_item_in_utc(sdk, published):
    company, _ = sdk
    company.return_value = rows(news(date=published))
    result = read(watch())
    assert result.status == "success"
    item, = result.items
    assert item.source_type == SourceType.OPENBB
    assert item.id == f"openbb:news:20250403T110000::{NEWS_URL}"
    assert item.title == "Orders rise" and str(item.url) == NEWS_URL
    assert item.content == "Rail deliveries increased." and item.author == "Jo"
    assert item.published_at == START + timedelta(hours=1)
    assert item.profile == "industry"
    assert item.metadata["symbols"] == ["RAIL", "PORT"]
    assert item.metadata["watchlist"] == "Logistics"
    assert item.metadata["provider"] == "benzinga"
    assert item.metadata["category"] == "transport"


def test_watchlist_supplies_missing_symbols(sdk):
    company, _ = sdk
    company.return_value = rows(news(symbols=None))
    result = read(watch())
    assert result.items[0].metadata["symbols"] == ["CARGO", "RAIL"]


@pytest.mark.parametrize("data", [rows(), rows(news(date=START - timedelta(seconds=1)))])
def test_empty_or_outdated_news_is_not_an_error(sdk, data):
    company, _ = sdk
    company.return_value = data
    result = read(watch())
    assert result.status == "empty" and result.successful == 1
    assert result.items == [] and result.failures == {}


@pytest.mark.parametrize(("left", "right", "count"), [
    ("shipping", "shipping", 1),
    ("shipping", "retail", 2),
    (["a", "b"], ["b", "a"], 2),
    (" industry ", "industry", 1),
    (None, "auto", 1),
])
def test_url_identity_takes_the_profile_route_into_account(sdk, left, right, count):
    result = read(watch("A", profile=left), watch("B", profile=right))
    assert result.successful == 2
    assert len(result.items) == count
    assert {str(item.url) for item in result.items} == {NEWS_URL}
    if count == 2:
        assert {item.metadata["watchlist"]: item.profile for item in result.items} == {
            "A": left, "B": right,
        }


@pytest.mark.parametrize("field", ["title", "url", "date"])
def test_missing_required_attribute_skips_one_article(sdk, field):
    company, _ = sdk
    incomplete = news(url="https://press.example/incomplete")
    delattr(incomplete, field)
    company.return_value = rows(incomplete, news())
    result = read(watch())
    assert result.status == "success"
    assert [str(item.url) for item in result.items] == [NEWS_URL]


@pytest.mark.parametrize("field", ["url", "body", "author", "title"])
@pytest.mark.parametrize("first", [False, True])
def test_bad_field_does_not_discard_neighboring_news(sdk, field, first):
    company, _ = sdk
    bad = news(url="https://press.example/invalid", title="Malformed")
    setattr(bad, field, {"invalid": True})
    company.return_value = rows(bad, news()) if first else rows(news(), bad)
    result = read(watch())
    assert result.status == "success"
    assert [item.title for item in result.items] == ["Orders rise"]


def test_one_provider_failure_does_not_cancel_other_watchlists(sdk):
    company, _ = sdk

    def retrieve(symbol, **options):
        if symbol == "BOAT":
            raise RuntimeError("feed unavailable")
        return rows(news())

    company.side_effect = retrieve
    result = read(watch("Sea", symbols=["BOAT"]), watch())
    assert result.status == "partial_failure"
    assert "feed unavailable" in result.failures["Sea"]
    assert [item.metadata["watchlist"] for item in result.items] == ["Logistics"]


@pytest.mark.parametrize(("raw", "symbols"), [
    ("CARGO,RAIL", ["CARGO", "RAIL"]),
    (" port , PORT, rail ,,", ["PORT", "RAIL"]),
    (["Rail", " air ", "rail"], ["RAIL", "AIR"]),
    ("", []),
    (None, []),
    (59, []),
])
def test_symbol_normalization_preserves_first_occurrence(raw, symbols):
    assert OpenBBScraper._parse_symbols(raw) == symbols


@pytest.mark.parametrize(("raw", "url"), [(None, None), (" \t ", None), (f" {NEWS_URL} ", NEWS_URL)])
def test_url_normalization(raw, url):
    assert OpenBBScraper._coerce_url(raw) == url


def test_filing_identity_uses_filing_date_and_not_period_end(sdk):
    company, filings = sdk
    company.return_value = rows()
    filings.return_value = rows(filing(filing_date=date(2025, 4, 2)), filing())
    result = read(watch(symbols=["RAIL"], profile=["money", "industry"]), fetch_filings=True)
    filings.assert_called_once_with(symbol="RAIL", provider="sec", limit=8)
    item, = result.items
    assert item.id == f"openbb:filing:20250403T000000::{FILING_URL}"
    assert item.published_at == START.replace(hour=0)
    assert item.author == "RAIL" and "10-Q" in item.title
    assert str(item.url) == FILING_URL
    assert all(part in item.content for part in ("Quarterly statement", "2025-03-31", "Inventory"))
    assert item.profile == ["money", "industry"]
    assert item.metadata["watchlist"] == "Logistics"
    assert item.metadata["symbols"] == ["RAIL"]
    assert item.metadata["provider"] == "sec"


def test_one_failed_symbol_still_leaves_other_filings_and_news(sdk):
    _, filings = sdk

    def retrieve(symbol, **options):
        if symbol == "CARGO":
            raise RuntimeError("no filing access")
        return rows(filing())

    filings.side_effect = retrieve
    result = read(watch(), fetch_filings=True)
    filings.assert_has_calls([
        call(symbol="CARGO", provider="sec", limit=8),
        call(symbol="RAIL", provider="sec", limit=8),
    ], any_order=True)
    assert result.status == "partial_failure"
    assert "no filing access" in result.failures["Logistics/filings/CARGO"]
    assert {str(item.url) for item in result.items} == {NEWS_URL, FILING_URL}


def test_filings_are_independent_of_company_feed_health(sdk):
    company, _ = sdk
    company.side_effect = RuntimeError("news offline")
    result = read(watch(symbols=["RAIL"]), fetch_filings=True)
    assert result.status == "partial_failure"
    assert "news offline" in result.failures["Logistics"]
    assert [str(item.url) for item in result.items] == [FILING_URL]
