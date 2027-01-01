"""Native bridge for local reading, model access and delivery."""

from __future__ import annotations

import asyncio
import base64
import hashlib
import io
import json
import logging
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
import webbrowser
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

import markdown
from pydantic import ValidationError
from rich.console import Console

from desktop import reader_files
from desktop.news_search import search_news
from desktop.platform_search import PlatformSearch
from src.scrapers.excerpts import story_text
from desktop.schedule import Schedule
from desktop.usage import Usage
from desktop.preferences import APP_NAME
from desktop.heat import METRICS, relative_positions
from desktop.sources import CHARTS, PLATFORMS, PUBLIC_FEEDS, bounded_items
from desktop.preferences import ROOT, Notice, Preferences, Settings, data_directory, system_vault
from src import __version__
from src.ai.client import OpenAIClient
from src.ai.errors import AIProviderUnavailableError
from src.common.files import atomic_write_text
from src.models import ContentItem, WeChatConfig
from src.orchestrator import NewsRadarOrchestrator
from src.services.wechat import (
    ILINK_BASE_URL, SESSION_FILE, ILinkClient, WeChatNotifier, WeChatSession,
)
from src.services.wechat_cli import _wait_for_login
from src.storage.manager import StorageManager

UI = Path(__file__).parent / "ui"


def document() -> str:
    html = (UI / "index.html").read_text(encoding="utf-8")
    scripts = "\n".join((UI / name).read_text(encoding="utf-8") for name in ("translate.js", "changes.js", "library.js", "signal-model.js", "signal-facts.js", "signal-event.js", "signal-links.js", "radar.js", "radar-ui.js", "reader.js", "app.js"))
    html = html.replace("/*STYLE*/", "\n".join((UI / name).read_text(encoding="utf-8") for name in ("style.css", "reader.css", "radar.css"))).replace("/*SCRIPT*/", scripts)
    for file in (UI / "brands").iterdir():
        if file.suffix in (".png", ".svg"):
            mime = "image/png" if file.suffix == ".png" else "image/svg+xml"
            html = html.replace(f"brands/{file.name}", f"data:{mime};base64," + base64.b64encode(file.read_bytes()).decode())
    for asset in ("landscape.svg", "icon.svg"):
        art = base64.b64encode((UI / asset).read_bytes()).decode()
        html = html.replace(asset, "data:image/svg+xml;base64," + art)
    return html.replace("__VERSION__", __version__)


def render_summary(text: str) -> str:
    import nh3
    # Only the trusted desktop application can create controls in the webview.
    return nh3.clean(
        markdown.markdown(text, extensions=["sane_lists"]),
        tags={"p", "h1", "h2", "h3", "h4", "br", "a", "strong", "em", "li", "ol", "ul",
              "hr", "blockquote", "code", "pre", "details", "summary"},
        attributes={"a": {"id", "href"}}, url_schemes={"https", "http"},
    )


class DesktopStorage(StorageManager):
    recipient = ""
    last_file: Path | None = None

    def board_history(self, filename="recent-boards.json"):
        path = self.data_dir / filename
        try:
            if path.is_symlink() or path.stat().st_size > 1_000_000:
                return {}
            data = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                return {}
            if filename == "recent-boards.json":
                return {name: data[name] for name in CHARTS + PUBLIC_FEEDS if name in data}
            return data
        except (OSError, ValueError):
            return {}

    def remember_boards(self, boards, prefs):
        # Only opaque public chart IDs and numeric rank observations may cross restarts.
        saved = {}
        for name in prefs.sources:
            if name not in CHARTS and not (name in PUBLIC_FEEDS and prefs.public_feed(name)):
                continue
            board = boards.get(name)
            if not isinstance(board, dict) or board.get("take") != prefs.take or type(board.get("at")) is not int:
                continue
            rows = board.get("rows")
            if not isinstance(rows, list) or not 0 < len(rows) <= 50:
                continue
            if all(isinstance(r, list) and len(r) == 4 and isinstance(r[0], str)
                   and re.fullmatch("[a-f0-9]{64}", r[0]) and type(r[1]) is int
                   and type(r[2]) is bool and type(r[3]) is int for r in rows):
                saved[name] = {"take": prefs.take, "at": board["at"], "rows": rows}
        atomic_write_text(self.data_dir / "recent-boards.json", json.dumps(saved))

    def save_daily_summary(self, date, markdown, language="zh"):
        stamp = datetime.now().strftime("%H%M%S%f")
        self.last_file = super().save_daily_summary(f"{date}_{stamp}", markdown, language)
        return self.last_file

    def load_subscribers(self):
        return [self.recipient] if self.recipient else []

    def history(self, query=""):
        query = query.strip().casefold()
        entries = []
        for path in sorted(self.summaries_dir.glob("newsradar-*.md"), reverse=True):
            if path.is_symlink() or not path.is_file():
                continue
            quick = path.name.endswith("-quick-zh.md")
            title = "本地速览" if quick else "每日简报"
            if path.name.endswith("-morning-zh.md"):
                title = "晨报"
            elif path.name.endswith("-evening-zh.md"):
                title = "晚报"
            try:
                stamp = datetime.fromtimestamp(path.stat().st_mtime)
                if query and query not in f"{stamp:%Y-%m-%d} {title}":
                    if query not in path.read_text(encoding="utf-8").casefold():
                        continue
            except (OSError, UnicodeError):
                continue
            entries.append({"id": path.name, "kind": "quick" if quick else "digest",
                            "time": stamp.isoformat(timespec="seconds"),
                            "title": f"{stamp.month}月{stamp.day}日 {title}"})
        return entries

    def read_digest(self, name: str):
        if name not in {entry["id"] for entry in self.history()}:
            raise Notice("请重新选择简报。")
        text = (self.summaries_dir / name).read_text(encoding="utf-8")
        return {"html": render_summary(text), "markdown": text, "id": name}


def chart_row(item):
    meta = item.metadata
    title, detail = story_text(item, 1200)
    metric = meta.get("trend_metric") or meta.get("feed_name") or ""
    source = ""
    if item.source_type.value in METRICS and "trend_rank" not in meta:
        field, count, unit = METRICS[item.source_type.value]
        prefix = "r/" if field == "subreddit" else "@"
        source = prefix + str(meta.get(field) or item.author or "")
        metric = f"{meta[count]} {unit}" if meta.get(count) is not None else source
    elif meta.get("score") is not None:
        metric = str(meta["score"]) + " 分"
    return {
        "platform": item.source_type.value, "title": title, "url": str(item.url),
        "boardId": hashlib.sha256(str(item.url).encode()).hexdigest(),
        "rank": meta.get("trend_rank", meta.get("chart_rank")),
        "timestamp": item.published_at.timestamp(), "metric": str(metric),
        "time": item.published_at.strftime("%m 月 %d 日 %H:%M"),
        "author": source or item.author or "", "detail": detail[:1200],
        "comments": [{"text": c.text, "likes": c.score} for c in item.comments or []],
        "discussion": meta.get("discussion_url", ""),
    }


def source_health(config, report, updated):
    """Report collection status without forwarding URLs, errors or subscriber details."""
    # The collector preserves the enabled registry order, including empty sources.
    health = {}
    for name, outcome in zip(config.sources.enabled_target_counts(), report.outcomes):
        if not outcome.items:
            empty = outcome.status == "empty"
            health[name] = {"status": "empty" if empty else "missing", "time": updated if empty else ""}
            continue
        first = outcome.items[0]
        snapshot = first.metadata.get("chart_provider") == "okdata.online"
        status = "partial" if outcome.status == "partial_failure" else "direct"
        health[name] = {"status": "snapshot" if snapshot else status, "time": updated}
        if "trend_rank" in first.metadata:
            health[name]["time"] = first.published_at.strftime("%m-%d %H:%M") + " 北京时间"
    return health


@dataclass
class ReadingBatch:
    items: list[ContentItem]
    positions: dict
    health: dict
    fetched_at: float
    updated: str

    def with_source(self, name: str, fresh: ReadingBatch) -> ReadingBatch:
        """Replace one platform in registry order without extending the full batch's lifetime."""
        groups = {key: [] for key in self.health}
        positions = {}
        for item in self.items:
            if item.source_type.value != name:
                groups[item.source_type.value].append(item)
                if item.id in self.positions:
                    positions[item.id] = self.positions[item.id]
        groups[name] = fresh.items
        return ReadingBatch(
            [item for group in groups.values() for item in group],
            positions | fresh.positions, self.health | fresh.health, self.fetched_at, self.updated,
        )

    def view(self):
        return {
            "items": [dict(chart_row(item), relative=self.positions.get(item.id)) for item in self.items],
            "updated": self.updated,
            "health": self.health,
        }


class Desktop:
    def __init__(self, directory: Path, vault):
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        self._settings = Settings(directory, vault)
        self._usage = Usage(directory)
        self._storage = DesktopStorage(str(directory))
        self._console = Console(file=io.StringIO(), color_system=None)
        self._search = PlatformSearch()
        self._busy = threading.Lock()
        self._task = None
        self._progress = {}
        self._code = ""
        self._cache: ReadingBatch | None = None

    def _connected(self):
        try:
            session = WeChatSession.load(self._storage.data_dir / SESSION_FILE)
            return bool(session and session.ready)
        except (OSError, ValueError, TypeError):
            return False

    def _state(self):
        settings = self._settings
        prefs = settings.prefs
        warning = settings.warning
        try:
            stored = {k: bool(settings.read(prefs, k)) for k in ("key", "hook", "password", "apify")}
        except Notice as exc:
            # A locked credential store must not block local history or public charts.
            stored = {}
            warning = str(exc)
        return {
            "prefs": prefs.model_dump(), "warning": warning, "stored": stored,
            "connected": self._connected(), "history": self._storage.history(),
        }

    def invoke(self, action, data=None):
        """Only expose fixed operations. Never return provider exceptions to JS."""
        data = data or {}
        try:
            with self._usage.track(self._settings.prefs):
                return {"ok": True, "value": self._dispatch(action, data)}
        except Notice as exc:
            message = str(exc)
        except asyncio.CancelledError:
            message = "操作已取消"
        except ValidationError:
            message = "请检查接口地址、模型名称和采集范围。"
        except AIProviderUnavailableError:
            message = "模型服务拒绝了请求，请检查密钥、模型权限和余额。"
        except Exception as exc:
            status = getattr(exc, "status_code", 0)
            message = {
                401: "密钥校验失败，请检查 API Key。", 403: "请检查模型访问权限。",
                404: "请检查接口地址和模型名称。", 429: "请求频繁，请稍后再试。",
            }.get(status, "操作未完成，请检查网络和当前设置。")
        return {"ok": False, "error": message}

    def _dispatch(self, action, data):
        if action == "usage":
            return self._usage.summary()
        if action in ("searchNews", "openSearch"):
            site = data.get("site", "cctv")
            if site == "cctv" and action == "searchNews":
                return search_news(data.get("keyword"))
            return self._search.query(site, data.get("keyword"), interactive=action == "openSearch")
        if action == "readerLoad":
            return reader_files.load(self._storage)
        if action == "readerSave":
            atomic_write_text(self._storage.data_dir / "reader.json", reader_files.library(data))
            return True
        if action == "progress":
            return self._progress.copy()
        if action == "cancel":
            task = self._task
            if task and not task.done() and not self._progress.get("publishing"):
                task.get_loop().call_soon_threadsafe(task.cancel)
            return
        if action == "code":
            if self._progress.get("verify"):
                self._code = str(data["code"]).strip()
            return
        if action == "open":
            url = data["url"]
            if reader_files.valid_link(url):
                webbrowser.open(url)
            return
        if action == "folder":
            folder = str(self._storage.summaries_dir)
            if sys.platform == "win32":
                os.startfile(folder)
            else:
                subprocess.Popen(["open", folder])
            return
        if action == "read":
            return self._storage.read_digest(data["id"])
        if action == "history":
            return self._storage.history(str(data.get("query", ""))[:200])
        if action == "rememberBoards":
            return self._storage.remember_boards(data, self._settings.prefs)
        if action == "autoTranslate":
            prefs = self._settings.prefs
            if prefs.autoTranslate != "on" or data.get("model") != prefs.model or data.get("endpoint") != prefs.endpoint:
                raise Notice("自动翻译设置已更改")
            return asyncio.run(self._translate(prefs, data))
        if action == "rememberTranslations":
            rows = data.get("rows", [])
            if not isinstance(rows, list) or len(rows) > 200 or any(
                not isinstance(row, list) or len(row) != 2 or
                any(not isinstance(s, str) or len(s) > 3000 for s in row) for row in rows
            ):
                raise Notice("翻译缓存无效")
            atomic_write_text(self._storage.data_dir / "public-translations.json",
                              json.dumps({"rows": rows, "at": int(time.time()*1000)}, ensure_ascii=False))
            return
        if not self._busy.acquire(blocking=False):
            raise Notice("正在处理上一项任务。")
        try:
            if action == "state":
                return {**self._state(), "boardHistory": self._storage.board_history(),
                        "publicTranslations": self._storage.board_history("public-translations.json")}
            if action in ("readerImport", "readerExport"):
                ok = reader_files.dialog(action == "readerExport", self._storage, self._settings)
                if ok and action == "readerImport":
                    self._cache = None
                return ok
            if action == "removeEntry":
                self._storage.read_digest(data["id"])
                (self._storage.summaries_dir / data["id"]).unlink()
                return self._storage.history()
            if action == "forget":
                field = data["field"]
                settings = self._settings
                changes = {"hook": {"webhook": False}, "password": {"email": False},
                           "key": {"autoTranslate": "ask"}, "apify": {}}
                if field not in changes or not settings.read(settings.prefs, field):
                    raise Notice("请选择已保存的凭据。")
                if field == "apify" and not settings.prefs.public_feed("twitter"):
                    changes[field]["publicFeeds"] = [n for n in PUBLIC_FEEDS if n == "twitter" or settings.prefs.public_feed(n)]
                previous = settings.prefs
                settings.save({**previous.model_dump(), **changes[field]}, {})
                settings.vault.delete_password(APP_NAME, previous.account(field))
                self._cache = None
                return self._state()
            if action == "deliver":
                return asyncio.run(self._deliver(data.get("text", "")))
            if action == "archive":
                text = data.get("markdown")
                if not isinstance(text, str) or not text.startswith("# 本地速览\n") or len(text) > 1_000_000:
                    raise Notice("速览内容无效，请重新生成。")
                self._storage.save_daily_summary(datetime.now().date().isoformat(), text, "quick-zh")
                return self._storage.history()
            if action == "save":
                if data["prefs"].get("wechat") and not self._connected():
                    raise Notice("请先扫码连接微信。")
                self._settings.save(data["prefs"], data.get("secrets", {}))
                self._cache = None
                return self._state()
            if action in ("refresh", "generate", "test", "connect", "translate"):
                return asyncio.run(self._run(action, data))
            raise Notice("未知操作")
        finally:
            self._progress, self._task, self._code = {}, None, ""
            self._console.file.seek(0)
            self._console.file.truncate()
            self._busy.release()

    async def _deliver(self, text):
        if not isinstance(text, str) or not text.strip() or len(text) > 100_000:
            raise Notice("请检查推送正文。")
        prefs = self._settings.prefs
        cfg = prefs.pipeline(deliver=True)
        if cfg.webhook:
            cfg.webhook.delivery = "summary"
            cfg.webhook.layout = "markdown"
        with self._settings.credentials(deliver=True, model=False):
            pub = NewsRadarOrchestrator(cfg, self._storage, console=self._console, base_dir=ROOT).publisher
        date = datetime.now().date().isoformat()
        sent = []
        self._progress = {"label": "正在推送", "publishing": True}
        if pub.webhook:
            results = await pub.webhook.send_daily_summary(
                summary=text, important_items=[], all_items_count=0, date=date, lang="zh", summarizer=pub.summarizer,
            )
            sent.append(f"群机器人 {sum(r.sent for r in results)}/{len(results)}")
        if pub.email:
            count = pub.email.send_daily_summary(text, f"追闻 · {date}", [prefs.recipient], language="zh")
            sent.append(f"邮件 {count}/1")
        if pub.wechat:
            result = await pub.wechat.send_daily_summary(text, "zh")
            sent.append(f"微信 {int(result.sent)}/1")
        if not sent:
            raise Notice("请选择推送渠道。")
        return " · ".join(sent)

    async def _translate(self, prefs, data):
        items = data.get("items", [])
        if not 1 <= len(items) <= 30 or sum(len(i["text"]) for i in items) > 5000:
            raise Notice("请缩小翻译范围。")
        key = self._settings.read(prefs, "key")
        if not key:
            raise Notice("请先连接模型。")
        client = OpenAIClient(prefs.pipeline().ai, api_key=key)
        try:
            return await asyncio.wait_for(client.complete(
                data["instruction"], json.dumps(items, ensure_ascii=False), max_tokens=4096
            ), timeout=90)
        finally:
            await client.client.close()

    async def _run(self, action, data):
        self._task = asyncio.current_task()
        settings, prefs = self._settings, self._settings.prefs
        if action == "connect":
            return await self._login()
        if action == "translate":
            return await self._translate(prefs, data)
        if action == "test":
            check = Preferences.model_validate(data["prefs"])
            key = data.get("key", "").strip() or settings.read(check, "key")
            if not key:
                raise Notice("请填写 API Key。")
            client = OpenAIClient(check.pipeline().ai, api_key=key)
            try:
                await asyncio.wait_for(client.complete("Reply with OK.", "OK", max_tokens=128), timeout=35)
                return "连接成功"
            finally:
                await client.client.close()

        generate = action == "generate"
        deliver = generate and data.get("deliver") is True
        source = None
        if action == "refresh" and "source" in data:
            source = data["source"]
            if not isinstance(source, str) or source not in PLATFORMS or source not in prefs.sources:
                raise Notice("请选择已启用的信息源。")
            prefs = prefs.model_copy(update={"sources": [source]})
        self._storage.recipient = prefs.recipient
        self._storage.last_file = None
        cfg = prefs.pipeline(deliver=deliver)
        if source and set(cfg.sources.enabled_target_counts()) != {source}:
            raise Notice("请检查该来源的订阅设置。")
        if generate:
            # Existing notifiers resolve credentials during construction, before any I/O.
            with settings.credentials(deliver=deliver):
                worker = NewsRadarOrchestrator(cfg, self._storage, console=self._console, base_dir=ROOT)
                client = worker.ai_client
        else:
            worker = NewsRadarOrchestrator(cfg, self._storage, console=self._console, base_dir=ROOT)
        try:
            self._progress = {"label": "正在读取热榜"}
            # Saving preferences invalidates the batch. Refresh always goes to the sources.
            if not generate or not self._cache or time.monotonic() - self._cache.fetched_at > 300:
                if not source:
                    self._cache = None
                batch = await self._collect(worker, prefs, source)
                if source:
                    result = batch.view()
                    if self._cache:
                        self._cache = self._cache.with_source(source, batch)
                    return result
                self._cache = batch
            items = self._cache.items
            result = self._cache.view()
            if not generate:
                return result
            if "selection" in data:
                allowed = {(i["platform"], i["url"], i["title"]) for i in data["selection"]}
                items = [item for item, row in zip(items, result["items"])
                         if (row["platform"], row["url"], row["title"]) in allowed]
                if not items or len(items) != len(allowed):
                    raise Notice("所选内容已变化，请刷新后重新选择。")
            self._progress = {"label": f"正在评选 {len(items)} 条热点"}
            merged = worker.merge_cross_source_duplicates([item.model_copy(deep=True) for item in items])
            scored = await worker.analyze_items(merged)
            self._progress = {"label": "正在合并相同话题"}
            with settings.feed_credentials(cfg):
                selection = await worker.select_digest_items(scored)
                selected = selection.items
            if not selected:
                raise Notice("本次没有入选条目，可调低评分门槛。")
            self._progress = {"label": f"正在撰写 {len(selected)} 条摘要"}
            enriched = await worker.enrich_items(selected)
            if not enriched.succeeded_count:
                raise Notice("摘要生成未完成，请检查模型配置。")
            result["selection"] = (
                f"采集 {len(items)} · 达标 {selection.threshold_count} · 入选 {len(selected)}"
                f" · 摘要完成 {enriched.succeeded_count}"
            )
            self._progress = {"label": "正在保存并推送" if deliver else "正在保存", "publishing": True}
            try:
                published = await worker.publisher.publish(
                    selected, total_fetched=len(items), date=datetime.now().date().isoformat(),
                    copy_for_pages=False,
                )
                labels = {"Webhook": "群机器人", "WeChat": "微信", "Email": "邮件"}
                result["delivery"] = " · ".join(
                    f"{labels.get(name, name)} {count.sent}/{count.expected}"
                    for digest in published for name, count in digest.deliveries.items()
                )
            except Exception:
                if self._storage.last_file is None:
                    raise
                result["delivery"] = "简报已保存，请检查推送设置。"
            result["digest"] = self._storage.read_digest(self._storage.last_file.name)
            result["history"] = self._storage.history()
            return result
        finally:
            if generate:
                await client.client.close()

    async def _collect(self, worker, prefs, source) -> ReadingBatch:
        cfg = worker.config
        with self._settings.feed_credentials(cfg):
            try:
                report = await worker.collector.fetch(datetime.now(timezone.utc) - timedelta(hours=24))
            except Exception:
                if source:
                    raise Notice("该来源暂时无法连接，请稍后重试。") from None
                raise
        posts = report.items
        if source:
            if not posts and report.outcomes and report.outcomes[0].status == "empty":
                raise Notice("该来源暂无新内容。")
            if not posts or report.all_failed or any(item.source_type.value != source for item in posts):
                raise Notice("该来源暂时无法连接，请稍后重试。")
        if not posts:
            raise Notice("热榜暂时无法连接，请检查网络后刷新。")
        positions = relative_positions(posts, self._storage.data_dir / "observations.sqlite3")
        items = list(bounded_items(posts, prefs.take))
        updated = datetime.now().strftime("%m-%d %H:%M")
        health = source_health(cfg, report, updated)
        if "twitter" in prefs.sources and not cfg.sources.twitter.enabled:
            health["twitter"] = {"status": "credentials", "time": ""}
        return ReadingBatch(items, positions, health, time.monotonic(), updated)

    async def _login(self):
        import qrcode
        import qrcode.image.svg

        def show_qr(value):
            image = qrcode.make(value, image_factory=qrcode.image.svg.SvgPathFillImage)
            encoded = base64.b64encode(image.to_string()).decode()
            self._progress = {"label": "用微信扫码并确认", "qr": "data:image/svg+xml;base64," + encoded}

        async def code():
            self._progress = {"label": "输入微信验证码", "verify": True}
            while not self._code:
                await asyncio.sleep(0.25)
            value, self._code = self._code, ""
            self._progress = {"label": "正在验证"}
            return value

        self._progress = {"label": "正在获取二维码"}
        result = await asyncio.wait_for(
            _wait_for_login(ILinkClient(), [], render_qr=show_qr, request_code=code), timeout=480,
        )
        if not result or not result.get("bot_token"):
            raise Notice("连接超时，请重新扫码。")
        WeChatSession(
            bot_token=result["bot_token"], base_url=(result.get("baseurl") or ILINK_BASE_URL).rstrip("/"),
            bot_id=result.get("ilink_bot_id") or "", user_id=result.get("ilink_user_id") or "",
            logged_in_at=datetime.now(timezone.utc).isoformat(),
        ).save(self._storage.data_dir / SESSION_FILE)
        self._progress = {"label": "请在微信里给机器人发送一条消息"}
        notifier = WeChatNotifier(WeChatConfig(), self._storage, console=self._console)
        deadline = time.monotonic() + 300
        while time.monotonic() < deadline:
            await notifier.refresh_context(timeout=15)
            if notifier.session and notifier.session.ready:
                return True
            await asyncio.sleep(1)
        raise Notice("请重新连接并向机器人发送消息。")


def main(*, smoke=False):
    import webview
    logging.disable(logging.CRITICAL)
    if smoke:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            from keyring.backends.null import Keyring
            bridge = Desktop(path, Keyring())
            assert bridge.invoke("state")["ok"]
            app = NewsRadarOrchestrator(Preferences().pipeline(), bridge._storage, base_dir=ROOT)
            assert "social-trends" in app.profiles.names
            assert "<strong>ok</strong>" in render_summary("**ok**")
            saved = bridge.invoke("archive", {"markdown": "# 本地速览\n\n- [NewsRadar](https://github.com/Batch-Li/NewsRadar)"})
            assert saved["ok"]
            reopened = bridge.invoke("read", {"id": saved["value"][0]["id"]})
            assert reopened["ok"] and "NewsRadar" in reopened["value"]["html"]
            assert "pywebviewready" in document()
            assert system_vault() is not None
        return
    bridge = Desktop(data_directory(), system_vault())
    window = webview.create_window(
        "追闻", html=document(), js_api=bridge,
        width=1220, height=820, min_size=(860, 615), text_select=True, background_color="#F6F7FA",
    )
    schedule = Schedule(bridge._storage, lambda: bridge._settings.prefs,
                        lambda message: window.evaluate_js(f"(window.newsNotice || (x=>window.pendingNotice=x))({json.dumps(message)})"))
    window.events.loaded += schedule.start
    window.events.closed += schedule.stop
    window.events.closed += bridge._search.stopped.set
    webview.start(gui="edgechromium" if sys.platform == "win32" else "cocoa",
                  private_mode=False, storage_path=str(data_directory() / "Browser"))
