"""Company news and optional regulatory filings from the OpenBB SDK."""

from __future__ import annotations

import asyncio
import logging
from datetime import UTC, date, datetime, time
from typing import Any

import httpx
from pydantic import ValidationError

from ..common.datetime import ensure_utc, parse_timestamp
from ..models import ContentItem, OpenBBConfig, OpenBBWatchlist, SourceType, profile_route_key
from .base import BaseScraper, FetchResult

logger = logging.getLogger(__name__)


class OpenBBScraper(BaseScraper):
    SOURCE_TYPE = SourceType.OPENBB

    def __init__(self, config: OpenBBConfig, http_client: httpx.AsyncClient):
        super().__init__({self.SOURCE_TYPE.value: config}, http_client)
        self.openbb_config = config
        self._obb = self._try_import_obb()

    @staticmethod
    def _try_import_obb() -> Any | None:
        try:
            from openbb import obb
        except ImportError:
            return None
        return obb

    async def fetch(self, since: datetime) -> FetchResult:
        result = FetchResult()
        cfg = self.openbb_config
        if not cfg.enabled:
            return result
        if self._obb is None:
            result.fail("openbb", ImportError("Install the openbb extra to enable this source"))
            return result

        cutoff = ensure_utc(since)
        for watchlist in cfg.watchlists:
            if not (watchlist.enabled and watchlist.symbols):
                continue
            await result.collect(watchlist.name, self._fetch_watchlist(watchlist, cutoff))
            if cfg.fetch_filings:
                for ticker in self._parse_symbols(watchlist.symbols):
                    await result.collect(
                        f"{watchlist.name}/filings/{ticker}",
                        self._fetch_filings(watchlist, ticker, cutoff),
                    )

        # Preserve the first watchlist's attribution for each URL and profile route.
        distinct = {}
        for item in result.items:
            key = (str(item.url), profile_route_key(item.profile))
            distinct.setdefault(key, item)
        result.items = list(distinct.values())
        return result

    async def _fetch_watchlist(
        self, watchlist: OpenBBWatchlist, since_utc: datetime
    ) -> list[ContentItem]:
        response = await asyncio.to_thread(
            self._obb.news.company,
            symbol=",".join(watchlist.symbols),
            provider=watchlist.provider,
            limit=watchlist.fetch_limit,
        )
        rows = getattr(response, "results", None) or ()
        news = (self._raw_to_item(row, watchlist, since_utc) for row in rows)
        return [item for item in news if item is not None]

    async def _fetch_filings(
        self, watchlist: OpenBBWatchlist, symbol: str, since_utc: datetime
    ) -> list[ContentItem]:
        provider = self.openbb_config.filings_provider
        response = await asyncio.to_thread(
            self._obb.equity.fundamental.filings,
            symbol=symbol,
            provider=provider,
            limit=watchlist.fetch_limit,
        )
        filings = []
        for row in getattr(response, "results", None) or ():
            published = self._filing_time(getattr(row, "filing_date", None), since_utc)
            link = self._coerce_url(getattr(row, "report_url", None))
            if published is None or not link:
                continue
            form = getattr(row, "report_type", None) or "filing"
            item = self._make_item(
                watchlist,
                subtype="filing",
                provider=provider,
                symbols=[symbol],
                published=published,
                url=link,
                title=f"{symbol} {form} ({published.date()})",
                content=self._filing_content(row),
                author=symbol,
            )
            if item is not None:
                filings.append(item)
        return filings

    @staticmethod
    def _filing_time(filed: Any, since: datetime) -> datetime | None:
        # A date describes an entire UTC day. Midnight with an explicit time
        # is instead an exact instant and must pass the ordinary timestamp test.
        if isinstance(filed, str):
            try:
                filed = date.fromisoformat(filed)
            except ValueError:
                pass
        if isinstance(filed, date) and not isinstance(filed, datetime):
            if filed < since.date():
                return None
            return datetime.combine(filed, time.min, tzinfo=UTC)
        instant = parse_timestamp(filed)
        return instant if instant is not None and instant > since else None

    @staticmethod
    def _filing_content(row: Any) -> str | None:
        fields = (
            ("primary_doc_description", ""),
            ("report_date", "Reporting period end: "),
            ("items", "Filing items: "),
        )
        lines = [
            f"{label}{value}"
            for field, label in fields
            if (value := getattr(row, field, None))
        ]
        return "\n".join(lines) or None

    def _raw_to_item(
        self, raw: Any, watchlist: OpenBBWatchlist, since_utc: datetime
    ) -> ContentItem | None:
        title = getattr(raw, "title", None)
        if not isinstance(title, str) or not title.strip():
            return None
        published = parse_timestamp(getattr(raw, "date", None))
        link = self._coerce_url(getattr(raw, "url", None))
        if not link or published is None or published <= since_utc:
            return None

        symbols = self._parse_symbols(getattr(raw, "symbols", None)) or watchlist.symbols
        return self._make_item(
            watchlist,
            subtype="news",
            provider=watchlist.provider,
            symbols=symbols,
            published=published,
            url=link,
            title=title.strip(),
            content=getattr(raw, "body", None) or getattr(raw, "excerpt", None),
            author=getattr(raw, "author", None) or (symbols[0] if symbols else None),
        )

    def _make_item(
        self,
        watchlist: OpenBBWatchlist,
        *,
        subtype: str,
        provider: str,
        symbols: list[str],
        published: datetime,
        url: str,
        title: str,
        content: str | None,
        author: str | None,
    ) -> ContentItem | None:
        metadata = {"watchlist": watchlist.name, "provider": provider, "symbols": symbols}
        if watchlist.category:
            metadata["category"] = watchlist.category
        native_id = self._derive_native_id(url, published)
        try:
            return ContentItem(
                id=self._generate_id(self.SOURCE_TYPE.value, subtype, native_id),
                source_type=self.SOURCE_TYPE,
                published_at=published,
                url=url,
                title=title,
                content=content,
                author=author,
                profile=watchlist.profile,
                metadata=metadata,
            )
        except ValidationError:
            logger.debug("Ignoring malformed OpenBB %s record", subtype)
            return None

    @staticmethod
    def _coerce_url(value: Any) -> str | None:
        return str(value or "").strip() or None

    @staticmethod
    def _parse_symbols(raw_symbols: Any) -> list[str]:
        if isinstance(raw_symbols, str):
            raw_symbols = raw_symbols.split(",")
        if not isinstance(raw_symbols, (list, tuple, set)):
            return []
        tickers = (str(token).strip().upper() for token in raw_symbols)
        return list(dict.fromkeys(ticker for ticker in tickers if ticker))

    @staticmethod
    def _derive_native_id(url: str, published: datetime) -> str:
        return f"{published:%Y%m%dT%H%M%S}::{url}"
