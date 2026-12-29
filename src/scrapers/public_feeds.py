"""Public charts for X, Reddit and Hacker News. No user credentials."""
# Copyright © 2026 Batch-Li

from datetime import datetime, timedelta
import hashlib
import re
from urllib.parse import quote

from bs4 import BeautifulSoup
import feedparser
import httpx

from ..models import ContentItem, SourceType
from .base import BaseScraper, FetchResult
from .excerpts import excerpt
from .china_trends import BEIJING, USER_AGENT, TrendSnapshots

URLS = {
    SourceType.TWITTER: "https://trends24.in/",
    SourceType.REDDIT: "https://www.reddit.com/r/popular/.rss",
    SourceType.HACKERNEWS: "https://news.ycombinator.com/rss",
}


class PublicFeedScraper(BaseScraper):
    def __init__(self, source: SourceType, settings, client: httpx.AsyncClient, snapshots: TrendSnapshots):
        super().__init__({}, client)
        self.source, self.snapshots = source, snapshots
        if source == SourceType.REDDIT:
            settings = settings.subreddits[0]
        self.settings = settings
        self.limit = settings.fetch_top_stories if source == SourceType.HACKERNEWS else settings.fetch_limit

    async def fetch(self, since: datetime) -> FetchResult:
        result = FetchResult()
        await result.collect(self.source.value, self._direct())
        if not result.items and self.source in (SourceType.TWITTER, SourceType.REDDIT):
            await result.collect("okdata.online", self._snapshot())
        return result

    async def _direct(self):
        r = await self.client.get(URLS[self.source], headers={"User-Agent": USER_AGENT}, timeout=7)
        r.raise_for_status()
        now = datetime.now(BEIJING)
        if self.source == SourceType.TWITTER:
            soup = BeautifulSoup(r.content, "html.parser")
            chart = soup.select_one("ol.trend-card__list")
            if chart is None:
                raise ValueError("Missing global trends")
            heading = chart.find_previous_sibling(attrs={"data-timestamp": True})
            if not heading:
                raise ValueError("Missing chart timestamp")
            stamp = datetime.fromtimestamp(float(heading["data-timestamp"]), BEIJING)
            if not -timedelta(minutes=5) <= now - stamp < timedelta(hours=12):
                raise ValueError("Expired global trends")
            return self._items([(a.get_text(strip=True), "", "") for a in chart.select("a.trend-link")],
                               stamp, "Trends24")
        rows = []
        for entry in feedparser.parse(r.content).entries:
            if self.source == SourceType.HACKERNEWS:
                url = entry.get("comments", "")
                if not re.fullmatch(r"https://news\.ycombinator\.com/item\?id=\d+", url):
                    continue
            else:
                url = entry.get("link", "")
                if not re.fullmatch(r"https://www\.reddit\.com/r/[\w]+/comments/[A-Za-z0-9]+/[^\s]*", url):
                    continue
            title = entry.get("title", "")
            body = entry.get("summary", "")
            if self.source == SourceType.REDDIT:
                content = entry.get("content") or [{}]
                post = BeautifulSoup(content[0].get("value") or body, "html.parser").select_one(".md")
                body = str(post) if post else ""
            rows.append((title, url, excerpt(title, body, 360)))
        return self._items(rows, now, "Hacker News" if self.source == SourceType.HACKERNEWS else "Reddit Popular")

    async def _snapshot(self):
        board, hours = ("x", 12) if self.source == SourceType.TWITTER else ("reddit-popular", 48)
        rows, stamp = await self.snapshots.get_board(board, hours)
        return self._items([(row.get("en") or row.get("zh"), "", "") for row in rows if isinstance(row, dict)],
                           stamp, "okdata.online")

    def _items(self, rows, stamp, provider):
        items, seen = [], set()
        for rank, (title, link, description) in enumerate(rows[:50], 1):
            if not isinstance(title, str):
                continue
            title = " ".join(title.split())
            if not title or len(title) > 500:
                continue
            if not link:
                search = "https://x.com/search?q=" if self.source == SourceType.TWITTER else "https://www.reddit.com/search/?q="
                link = search + quote(title.rstrip("…"), safe="")
            if link in seen or len(link) > 2083:
                continue
            seen.add(link)
            key = hashlib.sha256(link.encode()).hexdigest()[:20]
            items.append(ContentItem(
                id=self._generate_id(self.source.value, "popular", f"{stamp.date()}:{key}"),
                source_type=self.source, url=link, title=title, published_at=stamp, profile=self.settings.profile,
                content=f"{provider} · 第 {rank} 名 · 榜单时间 {stamp:%Y-%m-%d %H:%M} UTC+8\n{description}".rstrip(),
                metadata={"category": self.settings.category or self.source.value, "source_name": provider,
                          "chart_provider": provider, "trend_rank": rank, "trend_metric": provider,
                          "chart_size": min(len(rows), 50)},
            ))
            if len(items) >= self.limit:
                break
        if not items:
            raise ValueError("No usable public entries")
        return items
