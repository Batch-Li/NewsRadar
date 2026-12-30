"""Coordinate a NewsRadar briefing and expose each stage to other front ends."""

from collections import Counter
from datetime import datetime, timedelta, timezone
from functools import cached_property
from pathlib import Path

from rich.console import Console

from .ai.analyzer import ContentAnalyzer
from .ai.client import AIClient, create_ai_client
from .ai.enricher import ContentEnricher, EnrichmentBatchResult
from .ai.tokens import reset_usage
from .cli.icons import get_icons
from .cli.summary import RunSummary
from .models import Config, ContentItem
from .processing import ProfileRegistry, deduplication, filtering
from .processing.filtering import BalancedDigestResult
from .processing.selection import DigestSelector, FilteringPipelineResult
from .processing.tools import ToolRegistry
from .scrapers.collector import FetchReport, SourceCollector, sub_source_label
from .services.publisher import DigestPublisher
from .storage.manager import StorageManager


def _scored(items: list[ContentItem]) -> int:
    return sum(filtering.score_of(item, missing=-1) >= 0 for item in items)


class NewsRadarOrchestrator:
    """Own the shared clients, profile definitions and destinations for a run."""

    def __init__(
        self,
        config: Config,
        storage: StorageManager,
        console: Console | None = None,
        profiles: ProfileRegistry | None = None,
        *,
        base_dir: Path | None = None,
    ):
        self.config = config
        self.storage = storage
        self.console = console if console is not None else Console()
        self.icons = get_icons(config.display.icon_style)
        if profiles is None:
            profiles = ProfileRegistry.from_config(config, base_dir=base_dir)
        else:
            profiles.validate_config(config)
        self.profiles = profiles
        self.collector = SourceCollector(config, self.console, self.icons)
        self.selector = DigestSelector(
            config, self.console, self.icons, get_analyzer=lambda: self.analyzer
        )
        self.publisher = DigestPublisher(config, storage, profiles, self.console, self.icons)

    @cached_property
    def ai_client(self) -> AIClient:
        # A collection-only request can run without initializing any model.
        return create_ai_client(self.config.ai)

    @cached_property
    def analyzer(self) -> ContentAnalyzer:
        settings = self.config.ai
        return ContentAnalyzer(
            self.ai_client, self.profiles, console=self.console,
            concurrency=settings.analysis_concurrency, throttle_sec=settings.throttle_sec,
        )

    async def run(self, force_hours: int | None = None, *, export_pages: bool = False) -> None:
        reset_usage()
        summary = RunSummary(self.console, self.icons)
        try:
            self._progress("start", "NewsRadar - Starting aggregation...")
            self.publisher.check_subscriptions()
            since = self._determine_time_window(force_hours)
            self._progress("date", f"Fetching content since: {since:%Y-%m-%d %H:%M:%S} UTC")
            report, candidates = await self.collect_for_digest(since)
            summary.collection(report, len(candidates))
            if report.all_failed:
                raise RuntimeError(report.failure_message())
            if candidates:
                await self._briefing(candidates, report.total_fetched, export_pages, summary)
        except Exception as error:
            summary.finish(error)
            try:
                await self.publisher.notify_failure(error)
            except Exception as notification_error:
                self._progress("warning", f"Could not send failure notice: {notification_error}")
            raise
        summary.finish()

    async def _briefing(
        self,
        candidates: list[ContentItem],
        fetched: int,
        export_pages: bool,
        summary: RunSummary,
    ) -> None:
        analyzed = await self.analyze_items(candidates)
        summary.batch("Analysis", _scored(analyzed), len(candidates))
        selection = await self.select_digest_items(analyzed)
        chosen = selection.items
        summary.add("Selection", f"{len(chosen)} selected")
        self._print_selection(chosen)

        batch = await self.enrich_items(chosen)
        summary.batch("Enrichment", batch.succeeded_count, len(chosen))
        if batch.status == "failure":
            raise RuntimeError(
                f"Enrichment failed for all {len(chosen)} selected items: {', '.join(batch.failed_ids)}"
            )

        # IDs may recur in different profiles. The publisher selects each
        # language by the artifact on the specific item, preserving those routes.
        published = await self.publisher.publish(
            chosen,
            total_fetched=fetched,
            date=datetime.now(timezone.utc).date().isoformat(),
            copy_for_pages=export_pages,
        )
        summary.publication(published)

    def _progress(self, event: str, message: str) -> None:
        self.console.print(f"{self.icons[event]} {message}", markup=False, highlight=False)

    def _print_selection(self, items: list[ContentItem]) -> None:
        counts = Counter(f"{i.source_type.value}/{sub_source_label(i)}" for i in items)
        for source, total in sorted(counts.items()):
            self.console.print(
                f"      {self.icons['detail']} {source}: {total}", markup=False, highlight=False
            )

    def _determine_time_window(self, force_hours: int | None = None) -> datetime:
        hours = self.config.collection.time_window_hours if force_hours is None else force_hours
        return datetime.now(timezone.utc) - timedelta(hours=hours)

    async def fetch_all_sources(self, since: datetime) -> list[ContentItem]:
        fetched = await self.collector.fetch(since)
        return fetched.items

    async def collect_for_digest(
        self, since: datetime
    ) -> tuple[FetchReport, list[ContentItem]]:
        report = await self.collector.fetch(since)
        self._progress("fetched", f"Fetched {report.total_fetched} items from all sources")
        candidates = self.merge_cross_source_duplicates(report.items)
        removed = report.total_fetched - len(candidates)
        if removed:
            self._progress(
                "merge", f"Merged {removed} cross-source duplicates → {len(candidates)} unique items"
            )
        return report, candidates

    def merge_cross_source_duplicates(self, items: list[ContentItem]) -> list[ContentItem]:
        return deduplication.merge_cross_source_duplicates(items)

    async def analyze_items(self, items: list[ContentItem]) -> list[ContentItem]:
        self._progress("ai", "Analyzing content with AI...")
        scored = await self.analyzer.analyze_batch(items)
        if items and not _scored(scored):
            raise RuntimeError(f"AI analysis failed for all {len(items)} items: no valid scores returned.")
        return scored

    async def merge_topic_duplicates(
        self, items: list[ContentItem], *, log: bool = True
    ) -> list[ContentItem]:
        return await self.selector.merge_topic_duplicates(items, log=log)

    def passes_profile_filter(self, item: ContentItem, threshold: float | None = None) -> bool:
        return self.selector.passes_profile_filter(item, threshold)

    def apply_balanced_digest(
        self, items: list[ContentItem], *, log: bool = True
    ) -> BalancedDigestResult:
        return self.selector.balance(items, log=log)

    async def filter_items(
        self,
        items: list[ContentItem],
        *,
        threshold: float | None = None,
        topic_dedup: bool = True,
        apply_balance: bool = True,
        log: bool = True,
    ) -> FilteringPipelineResult:
        """Filter previously scored items without retrieving new discussions."""
        return await self.selector.select(
            items, threshold=threshold, topic_dedup=topic_dedup,
            expand_discussions=False, apply_balance=apply_balance, log=log,
        )

    async def select_digest_items(
        self,
        items: list[ContentItem],
        *,
        threshold: float | None = None,
        topic_dedup: bool = True,
        log: bool = True,
    ) -> FilteringPipelineResult:
        """Use full selection, including discussion updates before applying limits."""
        return await self.selector.select(
            items, threshold=threshold, topic_dedup=topic_dedup, log=log
        )

    async def enrich_items(self, items: list[ContentItem]) -> EnrichmentBatchResult:
        if not items:
            return EnrichmentBatchResult()

        self._progress("enrich", "Enriching with background knowledge...")
        settings = self.config.ai
        enricher = ContentEnricher(
            self.ai_client,
            self.profiles,
            settings.languages,
            console=self.console,
            tools=ToolRegistry(self.storage.summaries_dir),
            concurrency=settings.enrichment_concurrency,
        )
        outcome = await enricher.enrich_batch(items)
        self._progress("detail", f"Enriched {outcome.succeeded_count}/{len(items)} items")
        if outcome.failed_count:
            self._progress(
                "warning",
                f"Skipped {outcome.failed_count} items after enrichment failed: "
                + ", ".join(outcome.failed_ids),
            )
        return outcome
