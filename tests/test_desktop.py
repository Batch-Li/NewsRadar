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


@pytest.mark.parametrize("take,limit", [(10, 3), (30, 6), (50, 12), (37, 17)])
def test_volume_settings(tmp_path, take, limit):
    from desktop.preferences import ROOT
    from desktop.sources import CHARTS, PUBLIC_FEEDS
    from src.models import Config

    default = Preferences()
    assert (default.take, default.limit) == (30, 6)
    preset = Config.model_validate_json((ROOT / "data/config.cn.json").read_text())
    assert default.sources == CHARTS + PUBLIC_FEEDS
    assert CHARTS == ["weibo", "zhihu", "bilibili", "douyin", "baidu", "toutiao"]
    assert all(getattr(preset.sources, name).fetch_limit == default.take for name in CHARTS)
    assert all(preset.digest.category_groups[name].limit == default.limit for name in CHARTS)

    ui = Desktop(tmp_path, MemoryVault())
    prefs = Preferences(sources=["weibo", "reddit"], take=take, limit=limit, threshold=7)
    assert ui.invoke("save", {"prefs": prefs.model_dump()})["ok"]
    saved = Desktop(tmp_path, MemoryVault()).invoke("state")["value"]["prefs"]
    config = Preferences.model_validate(saved).pipeline()
    assert config.sources.weibo.fetch_limit == config.sources.reddit.subreddits[0].fetch_limit == take
    assert config.digest.category_groups["weibo"].limit == config.digest.category_groups["reddit"].limit == limit
    assert config.processing.profile_settings["social-trends"].threshold == 7


def test_migrate_only_the_old_default_boards(tmp_path):
    from desktop.preferences import Settings
    from desktop.sources import PUBLIC_FEEDS

    previous = ["weibo", "zhihu", "bilibili", "douyin", *PUBLIC_FEEDS]
    location = tmp_path / "settings.json"
    location.write_text(json.dumps({"sources": [*previous, "retired"], "github": "owner/repo"}))
    settings = Settings(tmp_path, MemoryVault())
    assert settings.prefs.sources == Preferences().sources
    assert settings.prefs.github == "owner/repo" and not settings.prefs.public_feed("github")
    location.write_text(json.dumps({"sources": previous}))
    assert Settings(tmp_path, MemoryVault()).prefs.sources == previous
    location.write_text(json.dumps({"sources": ["retired", "reddit"]}))
    assert Settings(tmp_path, MemoryVault()).prefs.sources == ["reddit"]
    location.write_text(json.dumps({"sources": ["retired"], "model": "private-model"}))
    settings = Settings(tmp_path, MemoryVault())
    assert settings.warning and settings.prefs.sources == [] and settings.prefs.model == "private-model"
    with pytest.raises(ValueError):
        settings.save({"sources": ["retired"]}, {})


def test_sources_and_secrets(tmp_path):
    ui = Desktop(tmp_path, MemoryVault())
    settings = Preferences(
        endpoint="https://example.org/v1/chat/completions", model="private-model",
        sources=PLATFORMS, xUsers="sample", reddit="technology", telegram="example", webhook=True,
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


def test_public_feed_switch_keeps_custom_targets_without_enabling_paid_sources(tmp_path):
    from desktop.sources import PUBLIC_FEEDS
    ui = Desktop(tmp_path, MemoryVault())
    prefs = Preferences(sources=PUBLIC_FEEDS, xUsers="saved", xReplies=True, reddit="technology",
                        github="saved/repo", publicFeeds=PUBLIC_FEEDS)
    saved = ui.invoke("save", {"prefs": prefs.model_dump()})
    assert saved["ok"]
    config = Preferences.model_validate(saved["value"]["prefs"]).pipeline().sources
    assert set(config.enabled_target_counts()) == set(PUBLIC_FEEDS)
    assert config.twitter.mode == "trends" and config.twitter.users == [] and not config.twitter.fetch_reply_text
    assert config.reddit.public_hot and config.github[0].type == "trending" and config.hackernews.front_page
    prefs.publicFeeds = []
    assert prefs.pipeline().sources.twitter.users == ["saved"]
    assert not ui.invoke("save", {"prefs": prefs.model_dump()})["ok"]


def test_refresh_only_enabled_subscription_without_reading_other_credentials(tmp_path, monkeypatch):
    prefs = Preferences(sources=["weibo", "twitter", "reddit"], xUsers="sample",
                        reddit="r/technology", take=7, comments=False)
    (tmp_path / "settings.json").write_text(prefs.model_dump_json())
    reads, calls = [], []
    vault = MemoryVault()
    monkeypatch.setattr(vault, "get_password", lambda service, name: reads.append(name))
    ui = Desktop(tmp_path, vault)

    async def fetch(self, since):
        sources = self.config.sources
        calls.append(sources.enabled_target_counts())
        target, = sources.reddit.subreddits
        assert (target.subreddit, target.fetch_limit, sources.reddit.fetch_comments) == ("technology", 7, 0)
        post = ContentItem(id="reddit:1", title="测试", url="https://example.org/post",
                           source_type="reddit", published_at=datetime.now(timezone.utc))
        return FetchReport([SourceFetchOutcome("Reddit", "success", [post])])

    monkeypatch.setattr(SourceCollector, "fetch", fetch)
    for invalid in (None, "", ["weibo"], "unknown", "zhihu"):
        assert not ui.invoke("refresh", {"source": invalid})["ok"]
    result = ui.invoke("refresh", {"source": "reddit"})["value"]
    assert not reads and calls == [{"reddit": 1}]
    assert result["health"] == {"reddit": {"status": "direct", "time": result["updated"]}}
    assert [item["platform"] for item in result["items"]] == ["reddit"]
    assert ui._cache is None and ui._settings.prefs == prefs
    assert "Apify" in ui.invoke("refresh", {"source": "twitter"})["error"]
    assert reads == [prefs.account("apify")] and calls == [{"reddit": 1}]


def test_refresh_one_chart_merges_only_successes_without_renewing_digest_cache(tmp_path, monkeypatch):
    ui = Desktop(tmp_path, MemoryVault())
    prefs = Preferences(sources=["weibo", "zhihu"])
    assert ui.invoke("save", {"prefs": prefs.model_dump(), "secrets": {"key": "fixture"}})["ok"]
    calls = []

    async def fetch(self, since):
        names = list(self.config.sources.enabled_target_counts())
        calls.append(names)
        if len(calls) == 2:
            return FetchReport([SourceFetchOutcome("微博", "failure", error="private diagnostic")])
        outcomes = []
        for name in names:
            number = len(calls)
            post = ContentItem(
                id=f"{name}:{number}", title=name, source_type=name, url=f"https://example.org/{name}/{number}",
                published_at=datetime(2026, 1, number, tzinfo=timezone.utc),
                metadata={"trend_rank": number, "chart_size": 10},
            )
            outcomes.append(SourceFetchOutcome(name, "success", [post]))
        return FetchReport(outcomes)

    monkeypatch.setattr(SourceCollector, "fetch", fetch)
    original = ui.invoke("refresh")["value"]
    batch = ui._cache
    failed = ui.invoke("refresh", {"source": "weibo"})
    assert not failed["ok"] and "private diagnostic" not in str(failed)
    assert ui._cache is batch and batch.view() == original
    partial = ui.invoke("refresh", {"source": "weibo"})["value"]
    assert list(partial["health"]) == ["weibo"]
    assert [item["platform"] for item in partial["items"]] == ["weibo"]
    assert ui._cache.fetched_at == batch.fetched_at and ui._cache.updated == batch.updated
    assert ui._cache.health == original["health"] | partial["health"]
    assert ui._cache.view()["items"] == partial["items"] + original["items"][1:]
    assert set(ui._cache.positions) == {"weibo:3", "zhihu:1"}

    # Stop before model analysis. Only an expired full batch should trigger collection.
    assert "重新选择" in ui.invoke("generate", {"selection": []})["error"]
    assert calls == [prefs.sources, ["weibo"], ["weibo"]]
    ui._cache.fetched_at -= 301
    assert ui.invoke("refresh", {"source": "weibo"})["ok"]
    assert "重新选择" in ui.invoke("generate", {"selection": []})["error"]
    assert calls[3:] == [["weibo"], prefs.sources]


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
    assert result["value"]["selection"] == "采集 1 · 达标 1 · 入选 1 · 摘要完成 1"
    assert not sent and "简报正文" in result["value"]["digest"]["html"]
    result = ui.invoke("generate", {"deliver":True})
    assert sent == ["https://example.org/messages"]
    assert len(result["value"]["history"]) == 2
    assert all(entry["kind"] == "digest" for entry in result["value"]["history"])
    assert not any(os.getenv(name) for name in ENV.values())


def test_locked_vault_keeps_public_sources_and_archives_available(tmp_path, monkeypatch):
    class LockedVault:
        def get_password(self, *_args):
            raise RuntimeError("private vault diagnostic")

    prefs = Preferences(sources=["weibo", "zhihu", "twitter"], xUsers="sample")
    (tmp_path / "settings.json").write_text(prefs.model_dump_json(), encoding="utf-8")
    ui = Desktop(tmp_path, LockedVault())
    state = ui.invoke("state")
    assert state["ok"] and state["value"]["warning"]
    assert "private vault" not in str(state)
    item = ContentItem(
        id="weibo:1", title="榜单", url="https://example.org/1", source_type="weibo",
        published_at=datetime.now(timezone.utc), metadata={"trend_rank": 1, "chart_provider": "okdata.online"},
    )

    async def fetch(self, since):
        assert not self.config.sources.twitter.enabled
        return FetchReport([
            SourceFetchOutcome("微博", "partial_failure", [item]),
            SourceFetchOutcome("知乎", "failure", error="private fetch diagnostic"),
        ])

    monkeypatch.setattr(SourceCollector, "fetch", fetch)
    result = ui.invoke("refresh")
    health = result["value"]["health"]
    assert "private fetch" not in str(result)
    assert health["weibo"]["status"] == "snapshot"
    assert health["zhihu"]["status"] == "missing"
    assert health["twitter"]["status"] == "credentials"
    assert "twitter" in ui.invoke("state")["value"]["prefs"]["sources"]

    text = "# 本地速览\n\n- [NewsRadar](https://example.org/1)"
    entry = ui.invoke("archive", {"markdown": text})["value"][0]
    assert entry["id"].endswith("-quick-zh.md")
    assert entry["kind"] == "quick"
    assert ui.invoke("history", {"query": "newsradar"})["value"] == [entry]
    assert ui.invoke("history", {"query": "未收录"})["value"] == []
    assert not ui.invoke("archive", {"markdown": "invalid"})["ok"]


def test_isolated_reader_and_native_bundle():
    html = document()
    assert "pywebviewready" in html and "window.previewApi = async" not in html
    pytest.importorskip("nh3")
    safe = render_summary('<img src="https://example.org/" onerror="bad()"><script>bad()</script>')
    assert "bad()" not in safe and "<img" not in safe


def test_relative_positions_use_native_depth_peers_and_unique_posts(tmp_path):
    from datetime import timedelta
    from desktop.heat import relative_positions

    now = datetime.now(timezone.utc)
    path = tmp_path / "samples.sqlite3"

    def post(i, *, community="sample", age=2, score=None):
        return ContentItem(
            id=f"reddit:{i}", title="Test", url=f"https://example.org/{i}",
            source_type="reddit", published_at=now - timedelta(hours=age),
            metadata={"score": score, "subreddit": community},
        )

    # Three independent reference groups. Only same-age posts in the same
    # subreddit qualify. A tie at the top shares the same percentile.
    peers = [post(i, score=min(8, i)) for i in range(10)]
    others = [post(12, age=8, score=1000), post(13, community="other", score=1000)]
    assert not relative_positions(peers[:9] + others, path, now=now)
    assert not relative_positions(peers[:9], path, now=now)
    results = relative_positions(peers + others, path, now=now)
    assert "reddit:12" not in results and "reddit:13" not in results
    assert results["reddit:8"] == results["reddit:9"]
    assert (results["reddit:9"]["place"], results["reddit:9"]["total"]) == (2, 10)
    peers[9].metadata["score"] = 100
    updated = relative_positions([peers[9]], path, now=now)["reddit:9"]
    assert (updated["place"], updated["total"]) == (1, 10)
    assert not relative_positions([], path, now=now + timedelta(days=31))

    chart = ContentItem(
        id="weibo:1", source_type="weibo", title="热搜", url="https://example.org/chart",
        published_at=now, metadata={"trend_rank":3, "chart_size":80},
    )
    result = relative_positions([chart], path, now=now)[chart.id]
    assert (result["place"], result["total"]) == (3, 50)


def test_translation_only_uses_saved_model_after_explicit_action(tmp_path, monkeypatch):
    calls = []

    class Client:
        def __init__(self, config, api_key):
            assert api_key == "test-only"
            self.client = self

        async def complete(self, system, user, max_tokens):
            calls.append(json.loads(user))
            return '{"items":[{"id":0,"text":"世界"}]}'

        async def close(self):
            pass

    monkeypatch.setattr("desktop.app.OpenAIClient", Client)
    app = Desktop(tmp_path, MemoryVault())
    request = {"instruction": "Translate", "items": [{"id": 0, "text": "World"}]}
    assert not app.invoke("translate", request)["ok"]
    assert app.invoke("save", {"prefs": Preferences().model_dump(), "secrets": {"key": "test-only"}})["ok"]
    assert not calls
    assert "世界" in app.invoke("translate", request)["value"]
    assert calls == [request["items"]]
    prefs = Preferences(autoTranslate="on")
    auto = {**request, "endpoint": prefs.endpoint, "model": prefs.model}
    assert not app.invoke("autoTranslate", auto)["ok"]
    assert app.invoke("save", {"prefs": prefs.model_dump()})["ok"]
    assert not app.invoke("autoTranslate", {**auto, "endpoint": "https://example.org"})["ok"]
    assert "世界" in app.invoke("autoTranslate", auto)["value"]
    assert calls == [request["items"], request["items"]]


def test_public_chart_history_excludes_raw_links_and_private_feeds(tmp_path):
    prefs = Preferences(sources=["zhihu", "weibo", "twitter"], xUsers="personal")
    (tmp_path / "settings.json").write_text(prefs.model_dump_json(), encoding="utf-8")
    ui = Desktop(tmp_path, MemoryVault())
    board = {"take": prefs.take, "at": 1000, "rows": [["a" * 64, 3, True, 0]]}
    unsafe = {**board, "rows": [["https://example.org/private", 3, True, 0]]}
    assert ui.invoke("rememberBoards", {"weibo": board, "zhihu": unsafe, "twitter": board})["ok"]
    state = Desktop(tmp_path, MemoryVault()).invoke("state")["value"]
    assert state["boardHistory"] == {"weibo": board}
    (tmp_path / "recent-boards.json").write_text(json.dumps({"weibo": board, "retired": board}))
    assert ui.invoke("state")["value"]["boardHistory"] == {"weibo": board}


def test_offline_bookmarks_and_search_permissions_survive_platform_retirement(tmp_path):
    ui = Desktop(tmp_path, MemoryVault())
    bookmark = dict(platform="retired", saved=True, public=True, url="https://example.org/a", title="旧收藏")
    items = [bookmark, {**bookmark, "saved": False}, {**bookmark, "url": "javascript:alert(1)"}]
    term = dict(keyword="科学", sites=["retired", "cctv", "zhihu"])
    data = dict(version=1, seq=3, follows=[term], items=items, rules=[])
    (tmp_path / "reader.json").write_text(json.dumps(data))
    loaded = ui.invoke("readerLoad")["value"]
    assert loaded["items"] == [{**bookmark, "platform": "archive", "public": False}]
    assert loaded["follows"] == [{**term, "sites": ["cctv", "zhihu"]}]
    assert ui.invoke("readerSave", loaded)["ok"]
    assert ui.invoke("readerLoad")["value"] == loaded


def test_reading_backup_is_portable_and_uses_only_reading_preferences(tmp_path):
    from desktop import reader_files
    source = Desktop(tmp_path / "source", MemoryVault())
    destination = Desktop(tmp_path / "destination", MemoryVault())
    prefs = Preferences(take=17, model="private-model", rss="https://example.org/private")
    assert source.invoke("save", {"prefs": prefs.model_dump(), "secrets": {"key": "private-secret"}})["ok"]
    lib = dict(version=1, seq=2, items=[], rules=[], follows=[dict(keyword="科学", muted=False, category="阅读")])
    assert source.invoke("readerSave", lib)["ok"]
    assert source.invoke("archive", {"markdown": "# 本地速览\n\n# 今日"})["ok"]
    path = tmp_path / "transfer.json"
    reader_files.backup(path, source._storage, prefs)
    text = path.read_text(encoding="utf-8")
    assert "private" not in text and "endpoint" not in text
    reader_files.restore(path, destination._storage, destination._settings)
    from_windows = json.loads(text)
    from_windows["library"]["follows"][0].update(active=True, sites=["weibo", "cctv"])
    row = from_windows["history"][0]
    row["markdown"] = row["markdown"].replace("\n", "\r\n")
    path.write_text(json.dumps(from_windows), encoding="utf-8")
    reader_files.restore(path, destination._storage, destination._settings)
    assert destination.invoke("readerLoad")["value"] == lib
    assert destination._settings.prefs.take == 17 and destination._settings.prefs.model != prefs.model
    entries = destination.invoke("history")["value"]
    assert len(entries) == 1
    assert not destination.invoke("removeEntry", {"id": "../reader.json"})["ok"]
    assert destination.invoke("readerLoad")["value"] == lib


def test_reviewed_delivery_preserves_edits_without_model_credentials(tmp_path, monkeypatch):
    ui = Desktop(tmp_path, MemoryVault())
    prefs = Preferences(webhook=True, platform="feishu")
    assert ui.invoke("save", {"prefs": prefs.model_dump(), "secrets": {"hook": "https://example.org/hook"}})["ok"]
    sent = []

    async def capture(self, **data):
        messages = self.build_daily_summary_messages(**data)
        sent.extend(m["summary"] for m in messages)
        return [SimpleNamespace(sent=True)]

    monkeypatch.setattr(WebhookNotifier, "send_daily_summary", capture)
    assert ui.invoke("deliver", {"text": "已编辑正文"})["ok"]
    assert sent == ["已编辑正文"]
    assert ui.invoke("usage")["value"]["calls"] == 0


def test_search_uses_only_fixed_platforms_and_public_video_links():
    from desktop.platform_search import SITES, PlatformSearch, public_videos

    assert set(SITES) == {"weibo", "zhihu", "bilibili", "douyin", "baidu", "toutiao"}
    with pytest.raises(ValueError):
        PlatformSearch().query("invalid", "test")
    html = ('<a href="//www.bilibili.com/video/BV123/?p=1"><h3>航<em>天</em></h3></a>'
            '<a href="https://other.invalid/video/BV77"><h3>广告</h3></a>')
    assert public_videos(html * 2) == [{"title": "航天", "url": "https://www.bilibili.com/video/BV123"}]


@pytest.mark.parametrize("site,address", [
    ("baidu", "https://www.baidu.com/s?tn=news&word=A%20%26%20B"),
    ("toutiao", "https://so.toutiao.com/search?keyword=A%20%26%20B&pd=information&dvpf=pc"),
])
def test_news_search_stays_in_the_platform_webview(monkeypatch, site, address):
    import sys
    from desktop.platform_search import PlatformSearch

    current = address
    scripts = []

    def window(title, url, **options):
        assert url == address and "js_api" not in options
        closed = SimpleNamespace(wait=lambda timeout: not options["hidden"], is_set=lambda: False)
        events = SimpleNamespace(closed=closed, loaded=SimpleNamespace(is_set=lambda: True))
        return SimpleNamespace(events=events, get_current_url=lambda: current, destroy=lambda: None,
                               run_js=lambda script: scripts.append(script) or '{"status":"verify"}')

    monkeypatch.setitem(sys.modules, "webview", SimpleNamespace(create_window=window))
    search = PlatformSearch()
    assert search.query(site, "A & B")["status"] == "verify"
    assert search.query(site, "A & B", interactive=True)["status"] == "retry"
    for current in (address.replace("https:", "http:"), f"https://{site}.com.invalid/",
                    f"https://user@{site}.com/", f"https://{site}.com:8443/"):
        assert search.query(site, "A & B")["status"] == "restricted"
    assert len(scripts) == 1 and json.dumps(site) in scripts[0]


def test_news_bookmarks_survive_transfer_without_search_permissions(tmp_path):
    from desktop import reader_files

    source = Desktop(tmp_path / "source", MemoryVault())
    destination = Desktop(tmp_path / "destination", MemoryVault())
    sites = ["weibo", "zhihu", "bilibili", "douyin", "baidu", "toutiao", "cctv"]
    term = dict(keyword="科学", sites=sites)
    items = [
        dict(platform="baidu", url="https://baijiahao.baidu.com/s?id=123", saved=True, public=False),
        dict(platform="toutiao", url="https://www.toutiao.com/article/456", saved=True, public=False),
        dict(platform="baidu", url="https://www.baidu.com/s?wd=science", public=True),
        dict(platform="toutiao", url="https://www.toutiao.com/trending/789/", public=True),
    ]
    invalid = [
        {**items[0], "url": "https://www.baidu.com/link?url=redirect"},
        {**items[0], "url": "https://baijiahao.baidu.com/s?id=123&from=search"},
        {**items[1], "url": "https://www.toutiao.com.invalid/article/456"},
        {**items[1], "url": "https://www.toutiao.com/trending/456/"},
        {**items[1], "saved": False},
    ]
    library = dict(version=1, seq=4, follows=[term], items=items, rules=[])
    assert source.invoke("readerSave", {**library, "items": items + invalid})["ok"]
    assert source.invoke("readerLoad")["value"] == library
    path = tmp_path / "transfer.json"
    reader_files.backup(path, source._storage, source._settings.prefs)
    assert json.loads(path.read_text(encoding="utf-8"))["library"] == library
    reader_files.restore(path, destination._storage, destination._settings)
    assert destination.invoke("readerLoad")["value"] == {**library, "follows": [dict(keyword="科学")]}
