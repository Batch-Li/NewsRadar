"""Web and local evidence providers used by enrichment blocks."""

import asyncio
from dataclasses import dataclass
from datetime import timezone
from itertools import islice
import logging
import math
import os
from pathlib import Path
from time import monotonic
from typing import Any

from ddgs import DDGS

from ..common.links import http_link
from ..models import ContentItem
from .history import HistorySearchTool, search_term

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ToolResult:
    request_id: str
    block_id: str
    tool: str
    results: list[dict[str, str]]


def _search_links(query: str, timeout: float) -> list[dict[str, Any]]:
    """Retry a page of unusable links once, within the original deadline."""
    remaining = timeout
    deadline = monotonic() + timeout
    for _ in range(2):
        if remaining <= 0:
            break
        engine = DDGS(timeout=max(1, int(remaining)))
        page = engine.text(query, max_results=10)
        if not page:
            break
        usable = (
            {**row, "href": link}
            for row in page
            if isinstance(row, dict) and (link := http_link(row.get("href")))
        )
        results = list(islice(usable, 3))
        if results:
            return results
        remaining = deadline - monotonic()
    return []


class WebSearchTool:
    name = "web_search"
    default_timeout_sec = 60.0

    @staticmethod
    def validate_arguments(arguments: dict[str, Any]) -> None:
        search_term(WebSearchTool.name, arguments)

    @classmethod
    def _timeout(cls) -> float:
        value = os.getenv("NEWSRADAR_WEB_SEARCH_TIMEOUT", "")
        try:
            seconds = float(value)
        except ValueError:
            return cls.default_timeout_sec
        return max(0.1, seconds) if math.isfinite(seconds) else cls.default_timeout_sec

    async def execute(self, arguments: dict[str, Any]) -> list[dict[str, str]]:
        self.validate_arguments(arguments)
        seconds = self._timeout()
        lookup = asyncio.to_thread(_search_links, arguments["query"].strip(), seconds)
        try:
            rows = await asyncio.wait_for(lookup, timeout=seconds)
            return [
                {
                    "title": str(row.get("title", "")),
                    "url": row["href"],
                    "text": str(row.get("body", "")),
                }
                for row in rows
            ]
        except TimeoutError:
            logger.warning("Web search timed out after %g seconds", seconds)
        except Exception as exc:
            logger.warning("Web search unavailable (%s)", type(exc).__name__)
        return []


class ToolRegistry:
    def __init__(self, summaries_dir: Path | None = None):
        providers = (WebSearchTool(), HistorySearchTool(summaries_dir))
        self._tools = {provider.name: provider for provider in providers}

    @property
    def names(self) -> set[str]:
        return set(self._tools)

    def validate_arguments(self, tool: str, arguments: dict[str, Any]) -> None:
        self._tools[tool].validate_arguments(arguments)

    async def execute(
        self,
        request_id: str,
        block_id: str,
        tool: str,
        arguments: dict[str, Any],
        current_item: ContentItem | None = None,
    ) -> ToolResult:
        provider = self._tools[tool]
        if isinstance(provider, HistorySearchTool) and current_item is not None:
            published = current_item.published_at
            if published.tzinfo is None:
                published = published.replace(tzinfo=timezone.utc)
            results = await provider.execute(
                arguments,
                before=published.astimezone(timezone.utc).date(),
                exclude_url=str(current_item.url),
            )
        else:
            results = await provider.execute(arguments)
        return ToolResult(request_id, block_id, tool, results)
