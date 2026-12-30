"""Apply digest quotas to an ordered stream of stories."""

from collections.abc import Callable
from dataclasses import dataclass, field

from ..models import ContentItem, DigestConfig


@dataclass
class BalancedDigestResult:
    items: list[ContentItem]
    enabled: bool = False
    group_counts: dict[str, int] = field(default_factory=dict)
    group_limits: dict[str, int | None] = field(default_factory=dict)
    duplicate_categories: list[str] = field(default_factory=list)


def score_of(item: ContentItem, missing: float = -1) -> float:
    analysis = item.processing.analysis if item.processing else None
    return analysis.score if analysis and analysis.score is not None else missing


def _group_index(
    digest: DigestConfig, result: BalancedDigestResult, warn: Callable[[str], None] | None
) -> dict[str, str]:
    owners: dict[str, str] = {}
    for key, group in digest.category_groups.items():
        result.group_limits[key] = group.limit
        for member in group.categories:
            owner = owners.setdefault(member, key)
            if owner != key and member not in result.duplicate_categories:
                result.duplicate_categories.append(member)
                if warn is not None:
                    warn(f"Warning: category '{member}' occurs in multiple groups, using '{owner}'.")
    result.group_limits.setdefault(digest.default_group, digest.default_group_limit)
    return owners


def apply_balanced_digest(
    items: list[ContentItem],
    digest: DigestConfig,
    *,
    presorted: bool = False,
    warn: Callable[[str], None] | None = None,
) -> BalancedDigestResult:
    if not (digest.category_groups or digest.max_items or digest.default_group_limit):
        return BalancedDigestResult(items)

    accepted = BalancedDigestResult([], enabled=True)
    owners = _group_index(digest, accepted, warn)
    ranked = items if presorted else sorted(items, key=score_of, reverse=True)
    for story in ranked:
        if digest.group_by == "profile":
            member = story.processing.classification.profile if story.processing else None
        else:
            member = story.metadata.get("category")
        group = owners.get(member) if isinstance(member, str) else None
        if group is None:
            group = digest.default_group

        limit = accepted.group_limits[group]
        used = accepted.group_counts.get(group, 0)
        if limit is not None and used >= limit:
            continue
        accepted.items.append(story)
        accepted.group_counts[group] = used + 1
        if len(accepted.items) == digest.max_items:
            break

    return accepted
