"""Time conventions for timestamps supplied by feeds and provider APIs."""

from datetime import UTC, datetime


def ensure_utc(moment: datetime) -> datetime:
    """Interpret an omitted offset as UTC, independently of the host time zone."""
    if moment.utcoffset() is None:
        return moment.replace(tzinfo=UTC)
    return moment.astimezone(UTC)


def parse_timestamp(value: object) -> datetime | None:
    """Accept native datetimes and ISO 8601 strings with optional offsets."""
    try:
        if isinstance(value, str):
            value = datetime.fromisoformat(value)
        return ensure_utc(value) if isinstance(value, datetime) else None
    except (ValueError, OverflowError):
        return None
