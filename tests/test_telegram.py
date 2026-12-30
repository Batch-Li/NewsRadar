"""Public Telegram previews, exercised through an in-memory HTTP transport."""

import asyncio
from datetime import datetime, timezone
from unittest.mock import AsyncMock

import httpx
import pytest

from src.models import TelegramConfig
from src.scrapers.telegram import TelegramScraper, TELEGRAM_WEB_BASES


SINCE = datetime(2025, 1, 1, tzinfo=timezone.utc)
PERMALINK = "https://telegram.me/lakes/7"


def bubble(number=7, body="Rain &amp; snow<br>Tonight", when="2025-01-01T08:10:00+08:00"):
    return f"""
    <div class="tgme_widget_message" data-post="lakes/{number}">
      <div class="tgme_widget_message_reply">
        <div class="tgme_widget_message_text"><a href="https://quoted.test/x">Yesterday</a></div>
      </div>
      <div class="tgme_widget_message_text js-message_text">{body}</div>
      <a class="tgme_widget_message_date" href="https://t.me/lakes/{number}">
        <time datetime="{when}"></time>
      </a>
    </div>"""


@pytest.fixture
def read(monkeypatch):
    sleep = AsyncMock()
    monkeypatch.setattr(asyncio, "sleep", sleep)
    urls = []

    def run(*responses, limit=10):
        queue = iter(responses)

        def handle(request):
            urls.append(request.url)
            answer = next(queue)
            if isinstance(answer, Exception):
                raise answer
            if isinstance(answer, str):
                return httpx.Response(200, text=answer)
            return answer

        async def collect():
            cfg = TelegramConfig(enabled=True, channels=[
                {"channel": "lakes", "category": "rain", "profile": "local", "fetch_limit": limit},
                {"channel": "unused", "enabled": False},
            ])
            async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
                return await TelegramScraper(cfg, client).fetch(SINCE)

        return asyncio.run(collect()), urls, sleep

    return run


def test_preview_retains_body_and_own_link_outside_quote(read):
    result, urls, _ = read(bubble())
    item, = result.items
    assert [u.path for u in urls] == ["/s/lakes"]
    assert item.id == "telegram:lakes:7"
    assert (item.title, item.content) == ("Rain & snow Tonight", "Rain & snow\nTonight")
    assert str(item.url) == item.metadata["msg_url"] == PERMALINK
    assert item.author == item.metadata["channel"] == "lakes"
    assert (item.profile, item.metadata["category"]) == ("local", "rain")
    assert item.published_at == SINCE.replace(minute=10)


@pytest.mark.parametrize("link", [
    "https://t.me/lakes/6", "https://telegram.me/lakes/6", "https://telegram.dog/lakes/6",
    "mailto:ice@cold.test", "https://telegram.me.lake.test/r", "https://lake.test/t.me/path",
])
def test_ordinary_web_links_become_canonical_without_losing_provenance(read, link):
    result, _, _ = read(bubble(body=f'<a href="{link}">telegram.me</a>'))
    item, = result.items
    assert str(item.url) == (link if ".test/" in link else PERMALINK)
    assert item.metadata["msg_url"] == PERMALINK


def test_recent_valid_messages_only_and_limit_from_newest_end(read):
    html = "".join([
        bubble(1), bubble(2), bubble(3), bubble(4, body=""),
        bubble(5, when="invalid"), bubble(6, when="2024-12-30T12:00:00Z"),
    ])
    result, _, _ = read(html, limit=5)
    assert [item.id for item in result.items] == ["telegram:lakes:2", "telegram:lakes:3"]


@pytest.mark.parametrize(("html", "expected"), [
    ('<div class="tgme_page"></div>', "failure"),
    ('<div class="tgme_channel_history"></div>', "empty"),
    (bubble(when="2024-01-01T00:00:00Z"), "empty"),
])
def test_groups_and_empty_channels_have_different_status(read, html, expected):
    result, urls, _ = read(html)
    assert len(urls) == 1 and result.status == expected
    if expected == "failure":
        assert "landing page" in result.failures["lakes"]


@pytest.mark.parametrize(("error", "same_host"), [
    (httpx.ConnectError("no route"), False),
    (httpx.Response(429, headers={"Retry-After": "3"}), True),
    (httpx.Response(429, headers={"Retry-After": "300"}), False),
])
def test_endpoint_selection_respects_retry_delay(read, error, same_host):
    result, urls, sleep = read(error, bubble())
    assert result.status == "success" and len(urls) == 2
    assert (urls[0].host == urls[1].host) == same_host
    if same_host:
        sleep.assert_awaited_once_with(3)
    else:
        sleep.assert_not_awaited()


def test_no_preview_hosts_reachable(read):
    result, urls, _ = read(*(httpx.ReadTimeout("proxy offline") for _ in TELEGRAM_WEB_BASES))
    assert result.status == "failure" and "proxy offline" in result.failures["lakes"]
    assert {str(url) for url in urls} == {f"{base}/lakes" for base in TELEGRAM_WEB_BASES}
