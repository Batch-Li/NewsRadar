"""Resolve the time range at the entry point of a collection run."""


def collection_hours(configured: int, override: int | None = None) -> int:
    hours = configured if override is None else override
    if type(hours) is int and hours >= 1:
        return hours
    raise ValueError("hours must be greater than 0")
