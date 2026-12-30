"""Choose digest stories in score order and account for each selection stage."""

from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass

from rich.console import Console

from ..ai.analyzer import ContentAnalyzer
from ..ai.errors import AIProviderUnavailableError
from ..ai.prompting.deduplication import TOPIC_DEDUP_SYSTEM, TOPIC_DEDUP_USER
from ..ai.utils import parse_json_response
from ..models import Config, ContentItem
from ..scrapers.twitter import expand_twitter_discussions
from . import deduplication, filtering
from .filtering import BalancedDigestResult


@dataclass
class FilteringPipelineResult:
    threshold_count: int
    topic_dedup_count: int
    balanced_digest: BalancedDigestResult
    eligible_count: int | None = None

    @property
    def items(self) -> list[ContentItem]:
        return self.balanced_digest.items

    @property
    def topic_dedup_removed(self) -> int:
        return self.threshold_count - self.topic_dedup_count

    @property
    def reanalysis_removed(self) -> int:
        retained = self.eligible_count
        return 0 if retained is None else self.topic_dedup_count - retained

    @property
    def balanced_digest_removed(self) -> int:
        return self.topic_dedup_count - self.reanalysis_removed - len(self.items)


class DigestSelector:
    def __init__(
        self,
        config: Config,
        console: Console,
        icons: dict[str, str],
        get_analyzer: Callable[[], ContentAnalyzer],
    ):
        self.config = config
        self.console = console
        self.icons = icons
        self._get_analyzer = get_analyzer

    def _message(self, icon: str, text: str) -> None:
        self.console.print(f"{self.icons.get(icon, '')} {text}", markup=False)

    async def select(
        self,
        items: list[ContentItem],
        *,
        threshold: float | None = None,
        topic_dedup: bool = True,
        expand_discussions: bool = True,
        apply_balance: bool = True,
        log: bool = True,
    ) -> FilteringPipelineResult:
        candidates = self._eligible_items(items, threshold)
        initial_count = len(candidates)
        if log:
            self._message("filter", f"Selected {initial_count} items with profile filters")

        if topic_dedup:
            candidates = await self._deduplicate_by_profile(candidates, log=log)
        unique_count = len(candidates)
        if log and initial_count > unique_count:
            self._message(
                "cleanup",
                f"Removed {initial_count - unique_count} topic duplicates → {unique_count} unique items",
            )

        reviewed_count = None
        if expand_discussions:
            changed = await expand_twitter_discussions(
                candidates,
                self.config.sources.twitter,
                icons=self.icons,
                log=self.console.print if log else None,
            )
            if changed:
                await self._reanalyze(changed, log=log)
                candidates = self._eligible_items(candidates, threshold)
            reviewed_count = len(candidates)

        digest = (
            self.balance(candidates, presorted=True, log=log)
            if apply_balance
            else BalancedDigestResult(candidates)
        )
        return FilteringPipelineResult(initial_count, unique_count, digest, reviewed_count)

    def passes_profile_filter(self, item: ContentItem, threshold: float | None = None) -> bool:
        processed = item.processing
        if processed is None or processed.analysis is None:
            return False
        if threshold is None:
            settings = self.config.processing.profile_settings.get(processed.classification.profile)
            threshold = settings.threshold if settings else None
        score = processed.analysis.score
        return threshold is None or (score is not None and score >= threshold)

    def _eligible_items(
        self, items: list[ContentItem], threshold: float | None
    ) -> list[ContentItem]:
        eligible = (item for item in items if self.passes_profile_filter(item, threshold))
        return sorted(eligible, key=filtering.score_of, reverse=True)

    async def _deduplicate_by_profile(
        self, items: list[ContentItem], *, log: bool
    ) -> list[ContentItem]:
        partitions: dict[str, list[ContentItem]] = defaultdict(list)
        for item in items:
            if item.processing:
                partitions[item.processing.classification.profile].append(item)

        # Preserve the original interleaving for score ties. A story ID can
        # occur under more than one profile, so track survivors by identity.
        excluded: set[int] = set()
        for profile, partition in partitions.items():
            settings = self.config.processing.profile_settings.get(profile)
            if len(partition) < 2 or (settings and not settings.topic_dedup):
                continue
            kept = await self.merge_topic_duplicates(partition, log=log)
            excluded.update(set(map(id, partition)).difference(map(id, kept)))
        return [item for item in items if id(item) not in excluded]

    async def merge_topic_duplicates(
        self, items: list[ContentItem], *, log: bool = True
    ) -> list[ContentItem]:
        if len(items) < 2:
            return items
        try:
            response = await self._get_analyzer().client.complete(
                system=TOPIC_DEDUP_SYSTEM,
                user=TOPIC_DEDUP_USER.format(items=deduplication.format_topic_items(items)),
            )
            parsed = parse_json_response(response)
            if not isinstance(parsed, dict):
                raise ValueError("Expected a JSON object with duplicate groups")
        except AIProviderUnavailableError:
            raise
        except Exception as exc:
            if log:
                self._message("warning", f"Topic deduplication skipped. {exc}")
            return items
        return deduplication.merge_topic_groups(
            items, parsed.get("duplicates"), log=self.console.print if log else None
        )

    async def _reanalyze(self, changed: list[ContentItem], *, log: bool) -> None:
        if not changed:
            return
        if log:
            self._message("ai", f"Re-analyzing {len(changed)} Twitter items with reply context")
        previous = [
            item.processing.analysis.model_copy(deep=True)
            if item.processing and item.processing.analysis else None
            for item in changed
        ]
        await self._get_analyzer().analyze_batch(changed)
        for item, first_pass in zip(changed, previous):
            if not item.processing or first_pass is None:
                continue
            current = item.processing.analysis
            if current is None or current.score is None:
                item.processing.analysis = first_pass

    def balance(
        self,
        items: list[ContentItem],
        *,
        presorted: bool = False,
        log: bool = True,
    ) -> BalancedDigestResult:
        def warning(message: str) -> None:
            self._message("warning", message)

        config = self.config.digest
        result = filtering.apply_balanced_digest(
            items, config, presorted=presorted, warn=warning if log else None
        )
        if log and result.enabled:
            self._message("balance", f"Balanced digest selected {len(result.items)}/{len(items)} items")
            for key, limit in result.group_limits.items():
                group = config.category_groups.get(key)
                count = result.group_counts.get(key, 0)
                if group is None and count == 0 and limit is None:
                    continue
                label = group.name if group and group.name else key
                self._message("detail", f"{label}: {count}/{limit or 'unlimited'}")
        return result
