"""Interpret HTTP retry deadlines without scheduling unbounded waits."""

import math
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime


def retry_after_seconds(
    value: str | None, *, default: float = 5, now: datetime | None = None
) -> float:
    """Keep fractional delays, but round absolute deadlines up to a full second."""
    if not value:
        return default
    try:
        delay = float(value)
    except ValueError:
        try:
            deadline = parsedate_to_datetime(value)
            if deadline.tzinfo is None:
                deadline = deadline.replace(tzinfo=UTC)
            remaining = deadline - (now or datetime.now(UTC))
            delay = math.ceil(remaining.total_seconds())
        except (TypeError, ValueError, OverflowError):
            return default
    return max(0, delay) if math.isfinite(delay) else default


def retry_delay_within_budget(value: str | None, *, budget: float = 60) -> float | None:
    """Decline a retry if the server asks for longer than the available time."""
    delay = retry_after_seconds(value)
    return delay if delay <= budget else None
