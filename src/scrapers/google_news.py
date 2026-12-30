"""Search Google News RSS and apply the caller's exact UTC cutoff."""

from __future__ import annotations

import calendar
import hashlib
import io
import logging
import math
from collections.abc import Mapping
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from itertools import islice
from typing import Any

import feedparser
import httpx
from pydantic import ValidationError

from ..common.datetime import ensure_utc
from ..common.html import feed_field, feed_text
from ..models import ContentItem, GoogleNewsConfig, SourceType
from .base import BaseScraper, FetchResult
from .feed import validate_feed

logger = logging.getLogger(__name__)


class GoogleNewsScraper(BaseScraper):
    SOURCE_TYPE = SourceType.GOOGLE_NEWS
    BASE_URL = "https://news.google.com/rss/search"

    def __init__(self, config: GoogleNewsConfig, http_client: httpx.AsyncClient):
        super().__init__({self.SOURCE_TYPE.value: config}, http_client)
        self.gn_config = config

    async def fetch(self, since: datetime) -> FetchResult:
        result = FetchResult()
        if self.gn_config.enabled and self.gn_config.query.strip():
            await result.collect("search", self._fetch_articles(since))
        return result

    async def _fetch_articles(self, since: datetime) -> list[ContentItem]:
        cfg = self.gn_config
        cutoff = self._ensure_utc(since)
        search = {
            "q": f"{cfg.query.strip()} {self._time_operator(cutoff)}",
            "hl": cfg.language,
            "gl": cfg.country,
            "ceid": cfg.ceid or f"{cfg.country}:{cfg.language}",
        }
        response = await self.client.get(self.BASE_URL, params=search, follow_redirects=True)
        response.raise_for_status()

        # A stream keeps feedparser from interpreting short payloads as paths or URLs.
        feed = feedparser.parse(io.BytesIO(response.content))
        if not validate_feed(feed, allow_mislabeled=True):
            raise ValueError("Invalid Google News RSS feed")

        items = map(self._entry_to_item, feed.entries)
        recent = (item for item in items if item is not None and item.published_at >= cutoff)
        return list(islice(recent, max(0, cfg.max_results)))

    def _time_operator(self, since: datetime) -> str:
        start = self._ensure_utc(since)
        elapsed = datetime.now(UTC) - start
        hours = max(1, math.ceil(elapsed.total_seconds() / 3600))
        if hours > 100:
            return f"after:{start.date()}"
        return f"when:{hours}h"

    def _entry_to_item(self, entry: Any) -> ContentItem | None:
        if not isinstance(entry, Mapping):
            return None
        link = entry.get("link")
        if not isinstance(link, str) or not link.strip():
            return None
        link = link.strip()
        title = feed_field(entry, "title").strip()
        published = self._parse_date(entry)
        if not title or published is None:
            return None

        cfg = self.gn_config
        publisher = self._extract_source_name(entry)
        metadata = {"gn_query": cfg.query}
        if publisher:
            metadata["source_name"] = publisher
        if cfg.category:
            metadata["category"] = cfg.category

        # IDs must stay stable when a feed updates the text of an existing story.
        key = str(entry.get("id") or link)
        native_id = hashlib.sha256(key.encode("utf-8")).hexdigest()[:16]
        try:
            return ContentItem(
                id=self._generate_id(self.SOURCE_TYPE.value, "article", native_id),
                source_type=self.SOURCE_TYPE,
                title=title,
                url=link,
                published_at=published,
                author=publisher,
                content=self._extract_content(entry),
                metadata=metadata,
                profile=cfg.profile,
            )
        except ValidationError:
            logger.debug("Skipping an invalid Google News entry")
            return None

    @staticmethod
    def _extract_source_name(entry: Any) -> str | None:
        source = entry.get("source")
        if isinstance(source, Mapping):
            name = source.get("title")
        elif isinstance(source, str):
            name = source
        else:
            name = getattr(source, "title", None)
        return (name.strip() or None) if isinstance(name, str) else None

    @staticmethod
    def _parse_date(entry: Any) -> datetime | None:
        for name in ("published", "updated", "created"):
            if name not in entry:
                continue
            parsed = entry.get(f"{name}_parsed")
            if parsed:
                try:
                    return datetime.fromtimestamp(calendar.timegm(parsed), UTC)
                except (IndexError, TypeError, ValueError, OverflowError, OSError):
                    pass
            try:
                return ensure_utc(parsedate_to_datetime(entry[name]))
            except (TypeError, ValueError, AttributeError, OverflowError):
                continue
        return None

    @staticmethod
    def _extract_content(entry: Any) -> str | None:
        for field in ("summary", "description"):
            if field in entry:
                return feed_field(entry, field) or None
        parts = entry.get("content")
        if isinstance(parts, list) and parts and isinstance(parts[0], Mapping):
            part = parts[0]
            return feed_text(part.get("value"), part.get("type")) or None
        return None

    @staticmethod
    def _ensure_utc(moment: datetime) -> datetime:
        return ensure_utc(moment)
