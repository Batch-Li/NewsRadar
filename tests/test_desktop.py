"""Desktop integration without real accounts, network requests or credentials."""

import json
import os
from datetime import datetime, timezone
from types import SimpleNamespace

import httpx
import pytest

from desktop.app import Desktop, document, render_summary
from desktop.preferences import ENV, PLATFORMS, Preferences
from src.models import ContentItem
from src.scrapers.collector import FetchReport, SourceCollector, SourceFetchOutcome
from src.services.webhook import WebhookNotifier


class MemoryVault:
    def __init__(self):
        self.secrets = {}

    def set_password(self, service, name, value):
        self.secrets[service, name] = value

    def get_password(self, service, name):
        return self.secrets.get((service, name))


def test_sources_and_secrets(tmp_path):
    ui = Desktop(tmp_path, MemoryVault())
    settings = Preferences(
        endpoint="https://example.org/v1/chat/completions", model="private-model",
        sources=PLATFORMS, xUsers="sample", telegram="example", webhook=True,
        email=True, sender="sender@example.org", recipient="reader@example.org",
    )
    cfg = settings.pipeline(deliver=True)
    assert cfg.ai.base_url == "https://example.org/v1"
    assert set(cfg.sources.enabled_target_counts()) == set(PLATFORMS)
    assert cfg.sources.twitter.users == ["sample"]
    assert cfg.sources.reddit.subreddits[0].subreddit == "technology"
    assert cfg.email.enabled and cfg.webhook.enabled
    assert not settings.pipeline().email and not settings.pipeline().webhook
    stub = "fixture-desktop-secret"
    response = ui.invoke("save", {"prefs":settings.model_dump(), "secrets":{
        "key":stub, "hook":"https://example.org/" + stub, "apify":stub, "password":stub,
    }})
    assert response["ok"] and all(response["value"]["stored"].values())
    assert stub not in json.dumps(response) + (tmp_path / "settings.json").read_text()
    settings.endpoint = "https://different.example.org/v1"
    changed = ui.invoke("save", {"prefs": settings.model_dump()})
    assert not changed["value"]["stored"]["key"]
    assert not ui.invoke("read", {"id":"../settings.json"})["ok"]
    assert not ui.invoke("generate")["ok"]


def test_desktop_generation_and_delivery(tmp_path, monkeypatch):
    pytest.importorskip("nh3")
    ui = Desktop(tmp_path, MemoryVault())
    settings = Preferences(endpoint="https://example.org/v1", model="test", sources=["weibo"],
                           webhook=True, platform="generic")
    assert ui.invoke("save", {"prefs":settings.model_dump(), "secrets":{
        "key":"fixture", "hook":"https://example.org/messages",
    }})["ok"]
    item = ContentItem(
        id="weibo:1", title="主题", url="https://example.org/topic", profile="social-trends",
        source_type="weibo", published_at=datetime.now(timezone.utc),
        content="一条测试新闻", metadata={"trend_rank":1,"category":"weibo","source_name":"微博热搜"},
    )
    async def fetch(self, since):
        return FetchReport([SourceFetchOutcome("微博", "success", [item])])

    async def respond(self, request, **kwargs):
        assert str(request.url) == "https://example.org/v1/chat/completions"
        messages = json.loads(request.content)["messages"]
        content = '{"score":8,"reason":"信息完整","summary":"测试","tags":[]}'
        if "Block contract" in messages[0]["content"]:
            content = '{"title":"摘要标题","blocks":[{"id":"summary","title":"摘要","content":"简报正文"}]}'
        return httpx.Response(200, request=request, headers={"content-type":"application/json"}, json={
            "id":"completion","created":1,"model":"test","object":"chat.completion",
            "choices":[{"message":{"content":content,"role":"assistant"},"index":0,"finish_reason":"stop"}],
        })

    sent = []
    async def deliver(self, **kwargs):
        sent.append(self.url)
        return [SimpleNamespace(sent=True)]

    monkeypatch.setattr(SourceCollector, "fetch", fetch)
    monkeypatch.setattr(httpx.AsyncClient, "send", respond)
    monkeypatch.setattr(WebhookNotifier, "send_daily_summary", deliver)
    assert ui.invoke("test", {"prefs":settings.model_dump()})["ok"]
    assert ui.invoke("refresh")["value"]["items"][0]["rank"] == 1
    result = ui.invoke("generate")
    assert result["ok"], result
    assert not sent and "简报正文" in result["value"]["digest"]["html"]
    result = ui.invoke("generate", {"deliver":True})
    assert sent == ["https://example.org/messages"]
    assert len(result["value"]["history"]) == 2
    assert not any(os.getenv(name) for name in ENV.values())


def test_isolated_reader_and_native_bundle():
    html = document()
    assert "pywebviewready" in html and "window.previewApi = async" not in html
    pytest.importorskip("nh3")
    safe = render_summary('<img src="https://example.org/" onerror="bad()"><script>bad()</script>')
    assert "bad()" not in safe and "<img" not in safe
