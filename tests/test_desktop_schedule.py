"""Offline coverage of the desktop's public-only timer and local archive."""
# Copyright © 2026 Batch-Li

import asyncio
import json
from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from desktop.preferences import Preferences
from desktop.schedule import Schedule, _fetch
from desktop.sources import CHARTS, PUBLIC_FEEDS
from src.scrapers.collector import SourceCollector
from src.storage.manager import StorageManager

MORNING = datetime(2026, 12, 29, 8)


def post(title, rank=1, source="weibo", snapshot=False):
    return SimpleNamespace(
        title=title, url=f"https://example.org/{source}/(story)/{rank}", source_type=SimpleNamespace(value=source),
        metadata={"trend_rank": rank, "chart_provider": "okdata.online" if snapshot else "public"},
    )


@pytest.fixture
def jobs(tmp_path, monkeypatch):
    storage = StorageManager(str(tmp_path))
    options = Preferences()
    messages = []
    schedule = Schedule(storage, lambda: options, messages.append)
    fetch = AsyncMock(return_value=[post("今日消息")])
    monkeypatch.setattr("desktop.schedule._fetch", fetch)
    return schedule, options, messages, fetch


def test_public_collector_never_constructs_private_routes_or_uses_auth(monkeypatch):
    def no_credentials(key, *_):
        assert key != "GITHUB_TOKEN"
        return None

    monkeypatch.setattr("src.scrapers.github.os", SimpleNamespace(getenv=no_credentials))

    async def inspect_collector(self, since):
        sources = self.config.sources
        assert not any(getattr(sources, name).fetch_comments for name in CHARTS)
        assert sources.twitter.mode == "trends"
        assert sources.reddit.public_hot and sources.hackernews.front_page
        assert [s.type for s in sources.github] == ["trending"]
        assert len(list(self._scrapers(None))) == len(CHARTS) + len(PUBLIC_FEEDS)
        return SimpleNamespace(items=[])

    monkeypatch.setattr(SourceCollector, "fetch", inspect_collector)
    assert asyncio.run(_fetch(CHARTS + PUBLIC_FEEDS, 10)) == []


def test_disabled_private_or_muted_only_causes_no_requests(jobs):
    scheduler, prefs, messages, fetch = jobs
    scheduler.tick(MORNING)
    prefs.alerts = True
    scheduler.tick(MORNING)
    scheduler.reader.write_text(json.dumps({"follows": [{"keyword": "AI", "muted": True}]}))
    scheduler.tick(MORNING)
    prefs.morning = True
    prefs.sources, prefs.publicFeeds = ["twitter", "rss", "github", "reddit", "telegram"], []
    scheduler.tick(MORNING)
    fetch.assert_not_awaited()
    assert not messages


def test_local_deadlines_restarts_and_follow_priority(jobs):
    scheduler, prefs, messages, fetch = jobs
    prefs.morning, prefs.evening, prefs.limit = True, True, 1
    prefs.sources, prefs.publicFeeds = ["weibo", "twitter", "github", "telegram", "rss", "reddit"], ["reddit"]
    scheduler.reader.write_text(json.dumps({
        "follows": [{"keyword": "图书馆"}],
        "rules": [{"keyword": "忽略", "mode": "block"}, {"keyword": "广告", "mode": "reduce"}],
    }))
    fetch.return_value = [post("普通内容"), post("图书馆广告", 2), post("图书馆开放时间", 3),
                          post("忽略", 1, "reddit"), post("图书馆开放时间！", 2, "reddit"),
                          post("未勾选", 1, "twitter"), post("私有内容", 1, "rss")]
    scheduler.tick(MORNING - timedelta(seconds=1))
    fetch.assert_not_awaited()
    scheduler.tick(MORNING)
    fetch.assert_awaited_once_with(["weibo", "reddit"], prefs.take)
    path, = scheduler.directory.glob("*-morning-zh.md")
    body = path.read_text()
    assert body.startswith("# 晨报") and "## 关注动态" in body and body.count("图书馆开放时间") == 1
    assert "%28story%29" in body
    assert not any(key in body for key in ["忽略", "未勾选", "私有内容", "广告"])
    prefs.morningTime = "08:30"
    again = Schedule(StorageManager(str(scheduler.reader.parent)), lambda: prefs, messages.append)
    again.tick(MORNING + timedelta(hours=1))
    assert fetch.await_count == 1
    again.tick(MORNING + timedelta(hours=11))
    assert len(list(scheduler.directory.glob("*-evening-zh.md"))) == 1
    again.tick(MORNING + timedelta(days=1, hours=5))
    assert fetch.await_count == 2
    assert messages == ["晨报已保存", "晚报已保存"]


def test_alerts_batch_only_new_direct_top_matches_and_expire(jobs):
    scheduler, prefs, messages, fetch = jobs
    prefs.alerts = True
    prefs.limit = 5
    scheduler.reader.write_text(json.dumps({
        "follows": [{"keyword": "ＡＩ"}, {"keyword": "研究"}, {"keyword": "交通", "muted": True}],
        "rules": [{"keyword": "广告", "mode": "reduce"}, {"keyword": "忽略", "mode": "block"}],
        "items": [{"title": "Discovery", "translated": "研究进展", "public": True}],
    }))
    fetch.return_value = [post("Railway"), post("AI 更新"), post("AI 更新！", 2, "zhihu"),
                          post("AI 广告"), post("交通"), post("AI 忽略"), post("AI 排名靠后", 6),
                          post("AI 旧闻", snapshot=True), post("Discovery", 2)]
    scheduler.tick(MORNING)
    assert messages == ["关注更新 · AI 更新 等 2 条"]
    assert "Discovery" not in scheduler.state.read_text() and "AI" not in scheduler.state.read_text()
    again = Schedule(StorageManager(str(scheduler.reader.parent)), lambda: prefs, messages.append)
    again.tick(MORNING + timedelta(minutes=29))
    assert fetch.await_count == 1
    again.tick(MORNING + timedelta(minutes=30))
    assert fetch.await_count == 2 and len(messages) == 1
    fetch.return_value = [post("AI 排名靠后", 1)]
    again.tick(MORNING + timedelta(hours=1))
    assert messages[-1] == "关注更新 · AI 排名靠后"
    again.tick(MORNING + timedelta(hours=51))
    assert len(messages) == 3


def test_failed_requests_back_off_and_window_close_prevents_writes(jobs):
    scheduler, prefs, messages, fetch = jobs
    prefs.morning = True
    fetch.return_value = []
    scheduler.tick(MORNING)
    scheduler.tick(MORNING + timedelta(seconds=30))
    assert fetch.await_count == 1

    async def close_during_work(*args):
        scheduler.stop()
        return [post("不应保存")]

    fetch.side_effect = close_during_work
    scheduler.tick(MORNING + timedelta(minutes=5))
    assert fetch.await_count == 2
    assert not messages and not list(scheduler.directory.glob("*.md"))
