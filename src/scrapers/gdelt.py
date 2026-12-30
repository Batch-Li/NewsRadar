"""GDELT DOC searches with a bounded retry for rate limits."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any

import httpx
from pydantic import ValidationError

from ..common.datetime import ensure_utc
from ..common.retry import retry_delay_within_budget
from ..models import ContentItem, GDELTConfig, SourceType
from .base import BaseScraper, FetchResult

logger = logging.getLogger(__name__)


def _read_articles(response: httpx.Response) -> list:
    """The DOC API can return a plain-text query diagnostic with HTTP 200."""
    response.raise_for_status()
    try:
        payload = response.json()
    except ValueError as error:
        text = "".join(c if c.isprintable() else " " for c in response.text)
        reason = " ".join(text.split())[:200] or "empty response"
        raise ValueError(f"GDELT returned no JSON: {reason}") from error

    if not isinstance(payload, dict):
        raise ValueError("GDELT returned an invalid response")
    rows = payload.get("articles")
    if rows is None:
        return []
    if not isinstance(rows, list):
        raise ValueError("GDELT returned an invalid article list")
    return rows


class GDELTScraper(BaseScraper):
    SOURCE_TYPE = SourceType.GDELT
    BASE_URL = "https://api.gdeltproject.org/api/v2/doc/doc"

    def __init__(self, config: GDELTConfig, http_client: httpx.AsyncClient):
        super().__init__({self.SOURCE_TYPE.value: config}, http_client)
        self.gdelt_config = config

    async def fetch(self, since: datetime) -> FetchResult:
        result = FetchResult()
        if self.gdelt_config.enabled and self.gdelt_config.query.strip():
            await result.collect("articles", self._fetch_articles(since))
        return result

    def _parameters(self, since: datetime) -> dict[str, str | int]:
        cfg = self.gdelt_config
        modifiers = {"sourcelang": cfg.language, "sourcecountry": cfg.country}
        terms = [cfg.query.strip()]
        terms.extend(f"{key}:{value}" for key, value in modifiers.items() if value)
        params: dict[str, str | int] = {
            "query": " ".join(terms),
            "mode": cfg.mode,
            "format": "json",
            "maxrecords": cfg.max_records,
            "sort": "datedesc",
        }
        if cfg.timespan:
            params["timespan"] = cfg.timespan
        else:
            params["startdatetime"] = f"{self._ensure_utc(since):%Y%m%d%H%M%S}"
            params["enddatetime"] = f"{datetime.now(UTC):%Y%m%d%H%M%S}"
        return params

    async def _fetch_articles(self, since: datetime) -> list[ContentItem]:
        # Freeze the search window across both requests.
        params = self._parameters(since)
        response = await self.client.get(self.BASE_URL, params=params, follow_redirects=True)
        if response.status_code == 429:
            wait = retry_delay_within_budget(response.headers.get("Retry-After"))
            if wait is not None:
                await asyncio.sleep(wait)
                response = await self.client.get(self.BASE_URL, params=params, follow_redirects=True)

        converted = map(self._raw_to_item, _read_articles(response))
        return [article for article in converted if article is not None]

    def _raw_to_item(self, raw: Any) -> ContentItem | None:
        if not isinstance(raw, Mapping):
            return None
        fields = (raw.get("title"), raw.get("url"), raw.get("seendate"))
        if not all(isinstance(value, str) and value.strip() for value in fields):
            return None
        title, link, timestamp = map(str.strip, fields)
        published = self._parse_seendate(timestamp)
        if published is None:
            return None

        cfg = self.gdelt_config
        metadata = {
            name: raw[name]
            for name in ("domain", "sourcecountry", "language")
            if raw.get(name) is not None
        }
        metadata["query"] = cfg.query
        if cfg.category:
            metadata["category"] = cfg.category
        try:
            return ContentItem(
                id=self._generate_id(self.SOURCE_TYPE.value, "article", f"{timestamp}::{link}"),
                source_type=self.SOURCE_TYPE,
                title=title,
                url=link,
                author=metadata.get("domain"),
                published_at=published,
                metadata=metadata,
                profile=cfg.profile,
            )
        except ValidationError:
            logger.debug("Discarding a malformed GDELT article")
            return None

    @staticmethod
    def _parse_seendate(value: str) -> datetime | None:
        try:
            return datetime.strptime(value, "%Y%m%dT%H%M%SZ").replace(tzinfo=UTC)
        except (TypeError, ValueError):
            return None

    @staticmethod
    def _ensure_utc(moment: datetime) -> datetime:
        return ensure_utc(moment)
