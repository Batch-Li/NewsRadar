"""URL equivalence for ingestion and topic grouping for analyzed stories."""

from collections.abc import Callable
from copy import deepcopy
from urllib.parse import unquote_plus, urlsplit

from rich.markup import escape

from ..models import ContentItem, profile_route_key
from ..scrapers.base import URL_IS_FALLBACK_KEY
from .content import comment_identity
from .filtering import score_of


_TRACKING_QUERY_PARAMETERS = {
    "_ga", "dclid", "fbclid", "gclid", "igshid", "li_fat_id", "mc_cid",
    "mc_eid", "msclkid", "ttclid", "twclid", "vero_id",
}


def _is_tracking(pair: str) -> bool:
    key = unquote_plus(pair.partition("=")[0]).lower()
    return key.startswith("utm_") or key in _TRACKING_QUERY_PARAMETERS


def deduplication_url_key(url: str) -> tuple[str, str, str, str, int | None, str, str]:
    location = urlsplit(url)
    port = location.port
    if (location.scheme, port) in {("https", 443), ("http", 80)}:
        port = None
    # Preserve the wire spelling and order of the remaining parameters.
    query = "&".join(pair for pair in location.query.split("&") if not _is_tracking(pair))
    return (
        location.scheme,
        location.username or "",
        location.password or "",
        location.hostname or "",
        port,
        location.path.rstrip("/") or "/",
        query,
    )


def merge_content(primary: ContentItem, dup: ContentItem) -> None:
    """Append new text and discussion to a chosen story, preserving comment types."""
    body = (primary.content or "").strip()
    addition = (dup.content or "").strip()
    if addition and addition not in body:
        label = f"--- From {dup.source_type.value} ---\n"
        body = "\n\n".join(filter(None, (body, label + addition)))
    primary.content = body or None

    known = set(map(comment_identity, primary.comments))
    for reply in dup.comments:
        identity = comment_identity(reply)
        if identity not in known:
            primary.comments.append(reply.model_copy(deep=True))
            known.add(identity)


def _text_size(story: ContentItem) -> int:
    return len(story.content or "") + sum(len(reply.text) for reply in story.comments)


def _combine_url_matches(matches: list[ContentItem]) -> ContentItem:
    best = max(range(len(matches)), key=lambda i: _text_size(matches[i]))
    result = matches[best].model_copy(deep=True)
    if len(matches) == 1:
        return result
    for index, extra in enumerate(matches):
        if index == best:
            continue
        merge_content(result, extra)
        for key, value in extra.metadata.items():
            # Vote counts are meaningful only on their native platform.
            if key == "score" and result.source_type != extra.source_type:
                continue
            if result.metadata.get(key) is None:
                result.metadata[key] = deepcopy(value)
    result.metadata["merged_sources"] = list(dict.fromkeys(m.source_type.value for m in matches))
    return result


def merge_cross_source_duplicates(items: list[ContentItem]) -> list[ContentItem]:
    """A fallback is the feed's address and carries no story identity."""
    by_route: dict[object, list[ContentItem]] = {}
    for story in items:
        if story.metadata.get(URL_IS_FALLBACK_KEY):
            key = object()
        else:
            key = (deduplication_url_key(str(story.url)), profile_route_key(story.profile))
        by_route.setdefault(key, []).append(story)
    return [_combine_url_matches(bucket) for bucket in by_route.values()]


def format_topic_items(items: list[ContentItem]) -> str:
    descriptions = []
    for position, story in enumerate(items):
        analysis = story.processing.analysis if story.processing else None
        tags = ", ".join(analysis.tags) if analysis else ""
        summary = analysis.summary if analysis else ""
        descriptions.append(
            f"[{position}] {story.title}\n    Tags: {tags or '—'}\n    Summary: {summary or '—'}"
        )
    return "\n\n".join(descriptions)


def _topic_clusters(groups: object, size: int) -> list[list[int]]:
    """Interpret the model's overlapping lists as connected components."""
    if not isinstance(groups, list):
        return []

    links: dict[int, set[int]] = {}
    for group in groups:
        if not isinstance(group, list):
            continue
        valid = {n for n in group if type(n) is int and 0 <= n < size}
        if len(valid) < 2:
            continue
        # A star is sufficient to connect a whole group, even for large lists.
        center = valid.pop()
        links.setdefault(center, set()).update(valid)
        for index in valid:
            links.setdefault(index, set()).add(center)

    components = []
    for first in sorted(links):
        if first not in links:
            continue
        stack, members = [first], []
        while stack:
            index = stack.pop()
            if index in links:
                members.append(index)
                stack.extend(links.pop(index))
        components.append(sorted(members))
    return components


def merge_topic_groups(
    items: list[ContentItem],
    groups: object,
    *,
    log: Callable[[str], None] | None = None,
) -> list[ContentItem]:
    omitted = set()
    for members in _topic_clusters(groups, len(items)):
        winner = max(members, key=lambda i: score_of(items[i]))
        primary = items[winner]
        for index in members:
            if index == winner:
                continue
            extra = items[index]
            if log is not None:
                log(f"   [dim]dedup: keep [{winner}] {escape(primary.title)}[/dim]")
                log(f"   [dim]       drop [{index}] {escape(extra.title)}[/dim]")
            merge_content(primary, extra)
            omitted.add(index)

    return [story for position, story in enumerate(items) if position not in omitted]
