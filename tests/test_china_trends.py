"""Offline tests for chart collection, failover, and briefing output."""

import asyncio
from datetime import datetime, timedelta, timezone
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
from pydantic import ValidationError
from rich.console import Console

from src.ai.summarizer import DailySummarizer
from src.cli import trends
from src.models import Config, SourcesConfig, TrendConfig
from src.orchestrator import NewsRadarOrchestrator
from src.scrapers.china_trends import BEIJING, OKDATA_URL, TrendSnapshots
from src.storage.manager import StorageManager


ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "data/config.cn.json"


def _board(name, hours=1):
    return {
        "id": name,
        "fetched_at": (datetime.now(timezone.utc) - timedelta(hours=hours)).isoformat(),
        "items": [{"rank": 1, "zh": "测试 [榜单] & #话题", "heat": 32000}],
    }


def _client(monkeypatch, handler):
    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kwargs: client)


def _pipeline(tmp_path):
    cfg = Config.model_validate_json(CONFIG.read_text(encoding="utf-8"))
    cfg.sources.baidu.enabled = cfg.sources.toutiao.enabled = False
    return NewsRadarOrchestrator(
        cfg, StorageManager(str(tmp_path)), console=Console(file=StringIO()), base_dir=ROOT
    )


def test_charts_opt_in_and_limits():
    assert SourcesConfig().enabled_target_counts() == {"hackernews": 1}
    for limit in (0, -1, 101, True):
        with pytest.raises(ValidationError):
            TrendConfig(fetch_limit=limit)


def test_official_chart_links_ranking_and_fallback():
    from desktop.charts import collect_charts
    from desktop.preferences import Preferences

    charts = Preferences().pipeline().sources.enabled_target_counts()
    assert {"toutiao", "baidu"} <= charts.keys()
    baidu = {"success": True, "data": {"cards": [{"component": "rankList", "content": [
        {"index": 0, "word": "高校 & 科研", "hotScore": "52000", "url": "https://example.com/",
         "desc": "研究团队发布了最新实验数据。"},
        {"index": 1, "word": "自然科学"},
    ]}]}}
    toutiao = {"status": "success", "fixed_top_data": [{"Title": "置顶"}], "data": [
        {"Title": "消息", "Url": "https://www.toutiao.com/article/289?foo=discard"},
        {"Title": "关注", "ClusterIdStr": "9138427190234567890"},
        {"Title": "不可信", "Url": "https://www.toutiao.com.example.org/trending/33"},
    ]}
    async def load(skip_baidu):
        def handle(request):
            if request.url.host == "top.baidu.com" and not skip_baidu:
                return httpx.Response(200, json=baidu)
            if request.url.host == "www.toutiao.com":
                return httpx.Response(200, json=toutiao)
            return httpx.Response(503)
        async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
            return (await collect_charts(client))["boards"]

    search, news = asyncio.run(load(False))
    assert search["platform"] == "baidu" and news["platform"] == "toutiao"
    assert [item["rank"] for item in search["entries"]] == [1, 2]
    first = search["entries"][0]
    assert first["detail"] == "研究团队发布了最新实验数据。"
    assert parse_qs(urlsplit(first["url"]).query) == {"wd": ["高校 & 科研"]}
    assert urlsplit(first["url"]).hostname == "www.baidu.com"
    assert [row["url"] for row in news["entries"]] == [
        "https://www.toutiao.com/article/289/", "https://www.toutiao.com/trending/9138427190234567890/"]
    assert [b["platform"] for b in asyncio.run(load(True))] == ["toutiao"]


def test_public_pages_export_only_chart_fields():
    from desktop.charts import collect_charts

    def handler(request):
        if request.url.host == "api.bilibili.com":
            return httpx.Response(200, json={"code": 0, "data": {"list": [
                {"bvid": "BV1ABC", "title": "标题", "desc": "<script>secret()</script>本周增加晚间讲解场次。 https://example.org/private", "owner": {"name": "作者"}},
            ]}})
        if str(request.url) == OKDATA_URL:
            return httpx.Response(200, json={"boards": [_board("douyin", 11), _board("unknown")]})
        return httpx.Response(403)

    async def collect():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await collect_charts(client)

    data = asyncio.run(collect())
    assert set(data) == {"updated", "boards"}
    direct, snapshot = data["boards"]
    assert [direct["platform"], snapshot["platform"]] == ["bilibili", "douyin"]
    assert not direct["snapshot"] and snapshot["snapshot"]
    assert snapshot["time"] < direct["time"]
    for board in data["boards"]:
        assert set(board) == {"platform", "time", "size", "snapshot", "entries"}
        assert all(set(entry) <= {"title", "rank", "url", "detail"} for entry in board["entries"])
    assert direct["entries"] == [{"title": "标题", "rank": 1, "url": "https://www.bilibili.com/video/BV1ABC",
                                  "detail": "本周增加晚间讲解场次。"}]


def test_chart_items_and_chinese_digest(monkeypatch, tmp_path):
    responses = {
        "weibo.com": {"ok": 1, "data": {"realtime": [
            {"word": "推广", "is_ad": 1}, None, {"word": " "},
            {"word": "A + B & #话题", "realpos": 2, "num": 5000},
            {"word": "A + B & #话题"}, {"word": "测试 [榜单] & #话题"}, {"word": "超出上限"},
        ]}},
        "api.zhihu.com": {"data": [
            {"target": {"type": "answer", "id": 13, "title": "非问题"}},
            {"target": {"id": 123, "title": "如何解释？", "excerpt": "问题补充"}, "detail_text": "10 万热度"},
        ]},
        "api.bilibili.com": {"code": 0, "data": {"list": [
            {"title": "无效", "bvid": "BV1/../../x"},
            {"bvid": "BV1ABC", "title": "视频", "desc": "视频简介", "owner": {"name": "UP主"}, "stat": {"view": 1234}},
        ]}},
        "www.douyin.com": {"status_code": 0, "data": {"word_list": [
            {"word": "话题", "position": 3, "sentence_id": "456", "hot_value": 180},
        ]}},
    }
    _client(monkeypatch, lambda request: httpx.Response(200, json=responses[request.url.host]))
    pipeline = _pipeline(tmp_path)
    pipeline.config.sources.weibo.fetch_limit = 2
    report, items = asyncio.run(pipeline.collect_for_digest(datetime.now(timezone.utc)))
    assert report.status == "success"
    weibo, second, zhihu, bili, douyin = items
    assert all(item.profile == "social-trends" for item in items)
    assert all(item.metadata["category"] == item.source_type.value for item in items)
    assert parse_qs(urlsplit(str(weibo.url)).query)["q"] == [weibo.title]
    assert weibo.metadata["trend_rank"] == 2 and second.title == "测试 [榜单] & #话题"
    assert str(zhihu.url) == "https://www.zhihu.com/question/123" and "问题补充" in zhihu.content
    assert str(bili.url) == "https://www.bilibili.com/video/BV1ABC" and bili.author == "UP主"
    assert str(douyin.url) == "https://www.douyin.com/hot/456"

    async def complete(system, user, **kwargs):
        if "duplicates" in user:
            return '{"duplicates":[]}'
        if "Block contract" in system:
            return '{"title":"热点","blocks":[{"id":"summary","title":"摘要","content":"话题简述"}]}'
        return '{"score":7,"reason":"议题明确","summary":"话题","tags":[]}'

    pipeline.ai_client = SimpleNamespace(complete=complete)

    async def render():
        selected = await pipeline.select_digest_items(await pipeline.analyze_items(items))
        assert (await pipeline.enrich_items(selected.items)).succeeded_count == len(items)
        return await pipeline.publisher.summarizer.generate_summary(
            selected.items, "2026-12-29", len(items), language="zh"
        )

    markdown = asyncio.run(render())
    assert "## 社交平台热点" in markdown and "话题简述" in markdown
    assert "微博热搜" in markdown and "热度 5,000" in markdown
    assert "播放 1,234" in markdown and "UP主" in markdown
    preview = DailySummarizer.generate_trend_preview(items)
    assert r"测试 \[榜单\] &amp; \#话题" in preview and "?/10" not in preview


def test_shared_snapshot_only_exposes_supported_boards():
    boards = [_board(name) for name in ("x", "reddit-popular", "unknown")]

    async def collect():
        transport = httpx.MockTransport(lambda request: httpx.Response(200, json={"boards": boards}))
        async with httpx.AsyncClient(transport=transport) as client:
            snapshots = TrendSnapshots(client)
            for board in boards[:2]:
                rows, _ = await snapshots.get_board(board["id"], 12)
                assert rows == board["items"]
            with pytest.raises(ValueError, match="Missing unknown board"):
                await snapshots.get_board("unknown", 12)

    asyncio.run(collect())


def test_shared_fallback_skips_stale_or_missing_boards(monkeypatch, tmp_path):
    calls = []
    board = _board("weibo", 10)

    def handler(request):
        if str(request.url) == OKDATA_URL:
            calls.append(request.url)
            return httpx.Response(200, json={"boards": [
                board, _board("bilibili"), _board("zhihu", 13), _board("unknown")
            ]})
        if request.url.host == "api.bilibili.com":
            return httpx.Response(200, json={"code": -352})
        return httpx.Response(403)

    _client(monkeypatch, handler)
    report = asyncio.run(_pipeline(tmp_path).collector.fetch(datetime.now(timezone.utc)))
    assert len(calls) == 1 and report.status == "partial_failure"
    assert [outcome.status for outcome in report.outcomes] == [
        "partial_failure", "failure", "partial_failure", "failure"
    ]
    assert [item.metadata["source_name"] for item in report.items] == [
        "微博热搜（okdata.online）", "B 站热搜（okdata.online）"
    ]
    assert "Outdated" in report.outcomes[1].error
    assert "Missing douyin board" in report.outcomes[-1].error
    weibo, bili = report.items
    assert weibo.published_at == datetime.fromisoformat(board["fetched_at"])
    assert weibo.id.startswith(f"weibo:trending:{weibo.published_at.astimezone(BEIJING).date()}:")
    assert parse_qs(urlsplit(str(bili.url)).query)["keyword"] == [bili.title]


def test_preview_filters_non_chart_sources_and_does_not_use_ai(monkeypatch, tmp_path, capsys):
    config = Config.model_validate_json(CONFIG.read_text(encoding="utf-8"))
    config.sources = SourcesConfig(weibo={"enabled": True}, hackernews={"enabled": True})
    monkeypatch.setattr(StorageManager, "load_config", lambda self: config)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("sys.argv", ["newsradar-trends"])
    requests = []

    def handler(request):
        requests.append(str(request.url))
        if str(request.url) == OKDATA_URL:
            return httpx.Response(200, json={"boards": [_board("weibo")]})
        return httpx.Response(503)

    _client(monkeypatch, handler)
    trends.main()
    assert requests == ["https://weibo.com/ajax/side/hotSearch", OKDATA_URL]
    assert "微博热搜（okdata.online）" in capsys.readouterr().out


def test_cctv_search_discards_tracking_and_malformed_results():
    from desktop.news_search import parse_results

    html = """<div class="tright"><span lanmu3="web_normal" lanmu1="https://news.cctv.com/2026/12/29/ARTI1.shtml">
        <a href="/redirect?private">航<font>天</font>报道</a></span><p class="bre">航天报道：研究人员发布了新的测量结果。</p>
        <span class="tim">发布时间：2026-12-29 10:00:00</span></div>"""
    rows = parse_results(html + html.replace("news.cctv.com", "news.cctv.com.invalid"))
    assert rows == [dict(title="航天报道", url="https://news.cctv.com/2026/12/29/ARTI1.shtml",
                         detail="研究人员发布了新的测量结果。", published="2026-12-29 10:00:00")]
    assert not parse_results("没有找到相关网页")
    with pytest.raises(ValueError):
        parse_results("<html>unavailable</html>")
