"""Check public comments and the read-only OpenCLI integration without a browser."""

import asyncio
import json
from datetime import datetime, timezone
from types import SimpleNamespace

import httpx
import pytest

from src.ai.summarizer import DailySummarizer
from src.models import ContentItem, SourceType, TrendConfig
from src.scrapers import trend_comments
from src.scrapers.base import FetchResult


def make_item(platform, url=None):
    return ContentItem(
        id=f"{platform}:trend:1", source_type=platform, title="今日 话题",
        url=url or f"https://www.{platform}.com/search",
        published_at=datetime.now(timezone.utc),
        metadata={"trend_rank": 1, "source_name": platform},
    )


def test_public_video_comment_limit_and_failure_isolation():
    items = [make_item("bilibili", f"https://www.bilibili.com/video/BV{i}") for i in range(3)]
    for i, item in enumerate(items, 1):
        item.metadata["aid"] = str(i)
    calls = []

    def handler(request):
        calls.append(request.url.params["oid"])
        if calls[-1] == "2":
            return httpx.Response(429)
        reply = {"oid": 1, "content": {"message": "一条[评论]"}, "member": {"uname": "作者"}, "like": 14}
        return httpx.Response(200, json={"code": 0, "data": {"replies": [
            dict(reply, invisible=True), dict(reply, oid=42), reply, reply,
            {"content": {"message": "超出上限"}},
        ]}})

    result = FetchResult(items, successful=1)
    config = TrendConfig(fetch_comments=1, comment_item_limit=2)
    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            await trend_comments.collect_trend_comments(result, config, client, "test")

    asyncio.run(run())
    assert calls == ["1", "2"] and result.status == "partial_failure"
    assert len(items[0].comments) == 1 and items[0].comments[0].score == 14
    assert not items[1].comments and not items[2].comments
    assert r"一条\[评论\]" in DailySummarizer.generate_trend_preview(items)


@pytest.mark.parametrize("platform, url, responses, commands, link", [
    ("zhihu", "https://www.zhihu.com/question/123", [[{"id": "456"}]],
     ["question", "answer-comments"], "https://www.zhihu.com/question/123/answer/456"),
    ("weibo", None, [[{"title": "#今日话题#", "id": "Abcd"}], [{"field": "id", "value": "1234"}]],
     ["search", "post", "comments"], "https://weibo.com/detail/1234"),
    ("douyin", None, [[{"desc": "#今日话题#", "url": "https://www.douyin.com/video/1234"}]],
     ["search", "comments"], "https://www.douyin.com/video/1234"),
    ("xiaohongshu", None, [[{"title": "今日话题", "url":
     "https://www.xiaohongshu.com/search_result/123456789012345678901234?xsec_token=fixture-only"}]],
     ["search", "comments"], "https://www.xiaohongshu.com/explore/123456789012345678901234"),
    ("bilibili", "https://www.bilibili.com/video/BV123", [],
     ["comments"], "https://www.bilibili.com/video/BV123"),
])
def test_opencli_discussions(monkeypatch, platform, url, responses, commands, link):
    item = make_item(platform, url)
    result = FetchResult([item], successful=1)
    calls = []
    payloads = iter([*responses, [{"content": "观点", "likes": 7}, {"text": "观点"}, {"text": "回复", "is_reply": True}]])

    def run(argv, **kwargs):
        calls.append(argv[2])
        assert argv[1] == platform
        return SimpleNamespace(returncode=0, stdout=json.dumps({"ok": True, "data": next(payloads)}))

    monkeypatch.setattr(trend_comments.subprocess, "run", run)
    config = TrendConfig(fetch_comments=3, comment_provider="opencli")
    asyncio.run(trend_comments.collect_trend_comments(result, config, None, "test"))
    assert calls == commands and item.metadata["discussion_url"] == link
    assert "fixture-only" not in item.model_dump_json()
    assert [c.text for c in item.comments] == ["观点"]
    assert item.comments[0].source_type == SourceType(platform)


def test_unrelated_posts_and_sensitive_errors(monkeypatch):
    item = make_item("xiaohongshu")
    result = FetchResult([item], successful=1)
    config = TrendConfig(fetch_comments=1, comment_provider="opencli")
    monkeypatch.setattr(trend_comments, "_opencli", lambda *args: [{"title": "无关"}])
    asyncio.run(trend_comments.collect_trend_comments(result, config, None, "test"))
    assert not item.comments and not result.failures

    def fail(*args):
        raise RuntimeError("fixture-only")

    monkeypatch.setattr(trend_comments, "_opencli", fail)
    asyncio.run(trend_comments.collect_trend_comments(result, config, None, "test"))
    assert result.status == "partial_failure" and "fixture-only" not in str(result.failures)
