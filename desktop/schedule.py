"""Local editions and follow alerts while the desktop window is open."""
# Copyright © 2026 Batch-Li

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import re
import threading
import unicodedata
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit

from rich.console import Console

from desktop.preferences import Preferences
from desktop.sources import CHARTS, PUBLIC_FEEDS, bounded_items
from src.common.files import atomic_write_text
from src.scrapers.collector import SourceCollector
from src.scrapers.excerpts import story_text

NAMES = dict(weibo="微博", zhihu="知乎", bilibili="B 站", douyin="抖音",
             baidu="百度", toutiao="今日头条",
             twitter="X", reddit="Reddit", github="GitHub", hackernews="Hacker News")
EDITIONS = {"morning": "晨报", "evening": "晚报"}
ALERT_INTERVAL = 30 * 60


async def _fetch(sources: list[str], take: int):
    # Build from a fresh public profile. Never pass a user's subscriptions,
    # model settings, comment options or delivery channels to the collector.
    cfg = Preferences(sources=sources, publicFeeds=PUBLIC_FEEDS, comments=False, take=take).pipeline()
    if set(cfg.sources.enabled_target_counts()) != set(sources):
        raise ValueError("Unexpected source configuration")
    collector = SourceCollector(cfg, Console(quiet=True), dict(fetch="", detail="", warning=""))
    report = await collector.fetch(datetime.now(timezone.utc) - timedelta(days=1))
    return list(bounded_items(report.items, take))


def _load(path: Path) -> dict:
    if not path.exists():
        return {}
    if path.is_symlink() or path.stat().st_size > 2_000_000:
        raise ValueError("Invalid schedule input")
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("Invalid schedule input")
    return data


def _fold(text: str) -> str:
    return unicodedata.normalize("NFKC", text).lower().strip()


def _terms(reader: dict, mode: str):
    patterns = []
    for term in reader.get("follows" if mode == "follow" else "rules", [])[:100]:
        if not isinstance(term, dict) or not isinstance(term.get("keyword"), str):
            continue
        enabled = not term.get("muted") if mode == "follow" else term.get("mode") == mode
        if not enabled:
            continue
        word = _fold(term["keyword"][:64])
        if word:
            left = r"(?<![a-z0-9])" if re.match("[a-z0-9]", word) else ""
            right = r"(?![a-z0-9])" if re.search("[a-z0-9]$", word) else ""
            patterns.append(left + re.escape(word) + right)
    return re.compile("|".join(patterns)).search if patterns else None


@dataclass(frozen=True)
class _Story:
    title: str
    url: str
    platform: str
    identity: str
    priority: int
    rank: int
    snapshot: bool
    detail: str = ""


def _stories(items, sources, reader):
    follow, block, reduce = (_terms(reader, mode) for mode in ("follow", "block", "reduce"))
    translations = {
        row["title"]: row["translated"][:500] for row in reader.get("items", [])[:1600]
        if isinstance(row, dict) and row.get("public") is True
        and isinstance(row.get("title"), str) and isinstance(row.get("translated"), str)
    }
    rows = []
    for item in items:
        source = item.source_type.value
        if source not in sources:
            continue
        meta = item.metadata
        title, detail = story_text(item)
        text = _fold(title + "\n" + translations.get(title, "") + "\n" + detail)
        identity = re.sub(r"[\W_]", "", _fold(title))
        if not identity or (block and block(text)):
            continue
        priority = 2 if reduce and reduce(text) else 0 if follow and follow(text) else 1
        rank = meta.get("trend_rank") or meta.get("chart_rank") or 50
        snapshot = meta.get("chart_provider") == "okdata.online"
        rows.append(_Story(title, str(item.url), source, identity, priority, rank, snapshot, detail))
    return sorted(rows, key=lambda row: (row.priority, row.rank))


def _edition(rows, limit: int, label: str, day: str) -> str:
    counts, seen, body = Counter(), set(), []
    section = ""
    for row in rows:
        if counts[row.platform] >= limit or row.identity in seen:
            continue
        counts[row.platform] += 1
        seen.add(row.identity)
        group = "热榜速览" if row.priority else "关注动态"
        if group != section:
            section = group
            body.append(f"## {section}")
        title = re.sub(r"([\\\[\]*_<>#\x60])", r"\\\1", row.title)
        path = urlsplit(row.url)
        search = "search" in path.path or path.hostname in {"s.weibo.com", "www.baidu.com"}
        link = "相关搜索" if search else "话题" if path.path.startswith("/trending/") else "原文"
        source = NAMES[row.platform] + (" · 快照" if row.snapshot else "")
        url = row.url.replace("(", "%28").replace(")", "%29")
        detail = re.sub(r"([\\\[\]*_<>#\x60])", r"\\\1", row.detail)
        summary = f"{detail}\n\n" if detail else ""
        body.append(f"### {title}\n\n{summary}- [{source} · {link}]({url})")
    if not body:
        return ""
    header = f"# {label}\n\n> {day} · 本地整理 · {len(seen)} 条"
    return "\n\n".join([header, *body]) + "\n"


def _alerts(rows, state: dict, stamp: float, limit: int) -> str:
    seen = {key: at for key, at in state.get("seen", {}).items() if 0 <= stamp - at < 48 * 3600}
    new = []
    for row in rows:
        if row.priority or row.snapshot or row.rank > limit:
            continue
        key = hashlib.sha256(row.identity.encode()).hexdigest()
        if key not in seen:
            new.append(row.title)
        seen[key] = stamp
    state.update(last=stamp, seen=seen)
    if not new:
        return ""
    return "关注更新 · " + new[0][:80] + (f" 等 {len(new)} 条" if len(new) > 1 else "")


class Schedule:
    """One serialized worker. Each edition has one stable file per local date."""

    def __init__(self, storage, preferences, notify):
        self.directory = storage.summaries_dir
        self.reader = storage.data_dir / "reader.json"
        self.state = storage.data_dir / "schedule.json"
        self.preferences = preferences
        self.notify = notify
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name="NewsRadar schedule", daemon=True)
        self._retry = 0

    def start(self):
        if self._thread.ident is None and not self._stop.is_set():
            self._thread.start()

    def stop(self):
        self._stop.set()

    def _run(self):
        while not self._stop.is_set():
            try:
                self.tick(datetime.now())
            except Exception:
                # The next attempt must still run. Never log a URL, title or user configuration.
                logging.getLogger(__name__).warning("Local edition unavailable")
                self._retry = datetime.now().timestamp() + 300
            self._stop.wait(30)

    def tick(self, now: datetime):
        prefs = self.preferences()
        if self._stop.is_set() or not (prefs.morning or prefs.evening or prefs.alerts):
            return
        sources = [s for s in prefs.sources if s in CHARTS or (s in PUBLIC_FEEDS and prefs.public_feed(s))]
        day, stamp = now.date().isoformat(), now.timestamp()
        if not sources or 0 < self._retry - stamp <= 300:
            return
        due = {}
        for key in EDITIONS:
            if not getattr(prefs, key):
                continue
            at = getattr(prefs, key + "Time")
            target = datetime.fromisoformat(day + "T" + at).replace(tzinfo=now.tzinfo)
            if timedelta(0) <= now - target < timedelta(hours=4):
                if not any(self.directory.glob(f"newsradar-{day}_*-{key}-zh.md")):
                    due[key] = self.directory / f"newsradar-{day}_{at.replace(':', '')}00-{key}-zh.md"
        state = _load(self.state) if prefs.alerts else {}
        check = prefs.alerts and not 0 <= stamp - state.get("last", 0) < ALERT_INTERVAL
        if not due and not check:
            return
        # Only a live follow should trigger network traffic between editions.
        if not due and not _terms(_load(self.reader), "follow"):
            return
        items = asyncio.run(_fetch(sources, prefs.take))
        if self._stop.is_set() or self.preferences() != prefs:
            return
        reader = _load(self.reader)
        rows = _stories(items, sources, reader)
        if not items or (due and not rows):
            self._retry = stamp + 300
            return
        messages = []
        for key, path in due.items():
            markdown = _edition(rows, prefs.limit, EDITIONS[key], day)
            if markdown and not path.exists():
                atomic_write_text(path, markdown)
                messages.append(EDITIONS[key] + "已保存")
        if check and _terms(reader, "follow"):
            message = _alerts(rows, state, stamp, prefs.limit)
            atomic_write_text(self.state, json.dumps(state))
            if message:
                messages.append(message)
        if messages and not self._stop.is_set():
            self.notify(" · ".join(messages))
