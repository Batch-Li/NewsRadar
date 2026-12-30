"""Shared formatting and deterministic merging for social feeds."""

import asyncio
import re
from collections.abc import Awaitable
from datetime import datetime
from email.utils import parsedate_to_datetime
from typing import Any

from ..common.datetime import ensure_utc, parse_timestamp
from ..models import ContentItem, profile_route_key
from .base import FetchResult

FeedRequest = tuple[str, Awaitable[list[ContentItem]]]


async def collect_feeds(targets: list[FeedRequest]) -> FetchResult:
    """Run feeds concurrently. Resolve duplicate posts in configuration order."""
    result = FetchResult()
    batches = await asyncio.gather(*(job for _, job in targets), return_exceptions=True)
    seen = set()
    for (label, _), batch in zip(targets, batches, strict=True):
        if isinstance(batch, Exception):
            result.fail(label, batch)
            continue
        if isinstance(batch, BaseException):
            raise batch
        result.successful += 1
        for item in batch:
            identity = item.id, profile_route_key(item.profile)
            if identity not in seen:
                seen.add(identity)
                result.items.append(item)
    return result


def repost_metadata(original: datetime | None, reposted: datetime | None) -> dict[str, str]:
    events = {"original_published_at": original, "reposted_at": reposted}
    return {event: moment.isoformat() for event, moment in events.items() if moment is not None}


def post_timestamp(value: object) -> datetime | None:
    """Accept ISO dates and the weekday-first timestamps used by X."""
    moment = parse_timestamp(value)
    if moment or not isinstance(value, str):
        return moment
    try:
        return ensure_utc(parsedate_to_datetime(value))
    except (TypeError, ValueError, OverflowError):
        return None


# A dot inside a version number, domain or handle belongs to the word.
_CJK_END = re.compile(r"[。！？]")
_SENTENCE_END = re.compile(r"[。！？]|[.!?]+(?![\w.!?])")


def post_title(text: str, fallback: str = "", *, cjk_only: bool = False) -> str:
    line = ((text or "").strip() or fallback.strip()).partition("\n")[0].strip()
    if len(line) <= 80:
        return line
    boundary = (_CJK_END if cjk_only else _SENTENCE_END).search(line, 0, 80)
    return line[:boundary.end() if boundary else 80]


def tweet_title(username: str, text: str) -> str:
    preview = text.replace("\n", " ").strip()
    suffix = "..." if len(preview) > 50 else ""
    return f"@{username}: {preview[:50]}{suffix}"


def card_text(card: dict, url: str) -> str:
    parts = [str(card.get(field) or "").strip() for field in ("title", "description")]
    return "\n".join(filter(None, [*parts, url]))


def count_or_zero(value: Any) -> int:
    try:
        return int(value)
    except (TypeError, ValueError, OverflowError):
        return 0
