"""Select active subscriptions, collect concurrently, and report in registry order."""

import asyncio
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal

import httpx
from rich.console import Console

from ..extractors import ExtractorRegistry
from ..models import SOURCE_REGISTRY, Config, ContentItem, SourceType
from .base import BaseScraper, FetchResult, FetchStatus, describe_error
from .bluesky import BlueskyScraper
from .china_trends import CHART_NAMES, ChinaTrendsScraper, TrendSnapshots
from .gdelt import GDELTScraper
from .github import GitHubScraper
from .google_news import GoogleNewsScraper
from .hackernews import HackerNewsScraper
from .mastodon import MastodonScraper
from .openbb import OpenBBScraper
from .public_feeds import PublicFeedScraper
from .reddit import RedditScraper
from .rss import RSSScraper
from .telegram import TelegramScraper
from .twitter import TwitterScraper
from .twitter_playwright import TwitterPlaywrightScraper


@dataclass
class SourceFetchOutcome:
    source_name: str
    status: FetchStatus
    items: list[ContentItem] = field(default_factory=list)
    error: str | None = None
    failures: dict[str, str] = field(default_factory=dict)

    @classmethod
    def from_result(cls, name: str, result: FetchResult) -> "SourceFetchOutcome":
        details = "; ".join(f"{key}: {reason}" for key, reason in result.failures.items())
        return cls(name, result.status, result.items, details or None, result.failures)

    def to_dict(self) -> dict[str, object]:
        fields: dict[str, object] = {
            "source": self.source_name,
            "status": self.status,
            "item_count": len(self.items),
        }
        if self.error:
            fields["error"] = self.error
        if self.failures:
            fields["failures"] = self.failures.copy()
        return fields


@dataclass
class FetchReport:
    outcomes: list[SourceFetchOutcome] = field(default_factory=list)

    @property
    def items(self) -> list[ContentItem]:
        return [story for source in self.outcomes for story in source.items]

    @property
    def total_fetched(self) -> int:
        return sum(len(source.items) for source in self.outcomes)

    @property
    def status(self) -> Literal["not_attempted", "success", "partial_failure", "failure"]:
        if not self.outcomes:
            return "not_attempted"
        if self.all_failed:
            return "failure"
        return "partial_failure" if self.failed_count else "success"

    @property
    def sources_with_errors(self) -> list[str]:
        return [
            source.source_name for source in self.outcomes
            if source.status in {"failure", "partial_failure"}
        ]

    @property
    def failed_count(self) -> int:
        return len(self.sources_with_errors)

    @property
    def all_failed(self) -> bool:
        return bool(self.outcomes) and all(s.status == "failure" for s in self.outcomes)

    def failure_message(self) -> str:
        reasons = (
            f"{s.source_name}: {s.error or 'unknown error'}"
            for s in self.outcomes if s.status == "failure"
        )
        return f"All {len(self.outcomes)} attempted sources failed ({'; '.join(reasons)})"

    def to_dict(self) -> dict[str, object]:
        counts = Counter(s.status for s in self.outcomes)
        return {
            "status": self.status,
            "attempted": len(self.outcomes),
            "successful": counts["success"] + counts["empty"],
            "empty": counts["empty"],
            "failed": self.failed_count,
            "partial_failure": counts["partial_failure"],
            "item_count": self.total_fetched,
            "sources": [s.to_dict() for s in self.outcomes],
        }


def sub_source_label(item: ContentItem) -> str:
    """Name the configured target, falling back to publisher or author."""
    data = item.metadata
    for key, marker in (("subreddit", "r/"), ("feed_name", ""), ("channel", "@")):
        if value := data.get(key):
            return f"{marker}{value}"

    if item.source_type == SourceType.BLUESKY:
        if query := data.get("query"):
            return f"search:{query}"
        if handle := data.get("handle"):
            return f"@{handle}"
    if item.source_type == SourceType.MASTODON:
        host = data.get("instance", "")
        if tag := data.get("hashtag"):
            return f"#{tag}@{host}"
        if account := data.get("acct"):
            return f"@{account}" if "@" in str(account) else f"@{account}@{host}"

    for key in ("repo", "watchlist", "source_name", "gn_query", "domain"):
        if value := data.get(key):
            return f"google_news:{value}" if key == "gn_query" else str(value)
    return item.author or "unknown"


class _UnavailableSource(BaseScraper):
    """Pass construction failures through the same reporting path as fetch errors."""

    def __init__(self, error: Exception):
        self.error = error

    async def fetch(self, since: datetime) -> FetchResult:
        raise self.error


class SourceCollector:
    def __init__(self, config: Config, console: Console, icons: dict[str, str]):
        self.config = config
        self.console = console
        self.icons = icons

    def _scrapers(self, client: httpx.AsyncClient) -> Iterator[tuple[str, BaseScraper]]:
        sources = self.config.sources
        active = sources.enabled_target_counts()
        snapshots = TrendSnapshots(client)

        # The registry defines order. Resolve classes per run so adapters remain replaceable.
        routes = {
            SourceType.GITHUB: ("GitHub", GitHubScraper),
            SourceType.HACKERNEWS: ("Hacker News", HackerNewsScraper),
            SourceType.RSS: ("RSS Feeds", RSSScraper),
            SourceType.REDDIT: ("Reddit", RedditScraper),
            SourceType.TELEGRAM: ("Telegram", TelegramScraper),
            SourceType.TWITTER: ("Twitter", TwitterScraper),
            SourceType.BLUESKY: ("Bluesky", BlueskyScraper),
            SourceType.MASTODON: ("Mastodon", MastodonScraper),
            SourceType.OPENBB: ("OpenBB", OpenBBScraper),
            SourceType.GDELT: ("GDELT", GDELTScraper),
            SourceType.GOOGLE_NEWS: ("Google News", GoogleNewsScraper),
        }
        if sources.twitter and sources.twitter.mode == "playwright":
            routes[SourceType.TWITTER] = ("Twitter", TwitterPlaywrightScraper)
        if sources.twitter and sources.twitter.mode == "trends":
            routes[SourceType.TWITTER] = ("X", PublicFeedScraper)
        if sources.hackernews.front_page:
            routes[SourceType.HACKERNEWS] = ("Hacker News", PublicFeedScraper)
        if sources.reddit.public_hot:
            routes[SourceType.REDDIT] = ("Reddit", PublicFeedScraper)

        for key, definition in SOURCE_REGISTRY.items():
            if not active.get(key):
                continue
            kind = SourceType(key)
            settings = getattr(sources, definition.config_field)
            if kind in CHART_NAMES:
                name, adapter = CHART_NAMES[kind], ChinaTrendsScraper
            else:
                name, adapter = routes[kind]
            try:
                if adapter in (ChinaTrendsScraper, PublicFeedScraper):
                    scraper = adapter(kind, settings, client, snapshots)
                elif kind == SourceType.RSS:
                    scraper = RSSScraper(settings, client, ExtractorRegistry(self.config.extractors))
                else:
                    scraper = adapter(settings, client)
            except Exception as error:
                scraper = _UnavailableSource(error)
            yield name, scraper

    async def fetch(self, since: datetime) -> FetchReport:
        if self.config.sources.ossinsight.enabled:
            self.console.print(
                self.icons.get("warning", ""),
                "OSS Insight API was shut down on 2026-12-04. Skipping sources.ossinsight.",
                markup=False,
            )
        async with httpx.AsyncClient(timeout=30.0) as client:
            jobs = [self.fetch_source(name, scraper, since) for name, scraper in self._scrapers(client)]
            return FetchReport(await asyncio.gather(*jobs))

    async def fetch_source(
        self, name: str, scraper: BaseScraper, since: datetime
    ) -> SourceFetchOutcome:
        self.console.print(self.icons.get("fetch", ""), f"Fetching from {name}...", markup=False)
        try:
            result = await scraper.fetch(since)
            outcome = SourceFetchOutcome.from_result(name, result)
        except Exception as error:
            reason = describe_error(error)
            self.console.print(f"   Failed to fetch {name}: {reason}", markup=False)
            return SourceFetchOutcome(name, "failure", error=reason)

        self.console.print(f"   Found {len(outcome.items)} items from {name}", markup=False)
        counts = Counter(map(sub_source_label, outcome.items))
        if len(counts) > 1:
            for target, total in sorted(counts.items()):
                self.console.print(
                    f"      {self.icons.get('detail', '-')} {target}: {total}", markup=False
                )
        for target, reason in outcome.failures.items():
            self.console.print(f"   {name}/{target}: {reason}", markup=False)
        return outcome
