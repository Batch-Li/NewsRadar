"""Shared adapter contract and accounting for independent requests."""

from abc import ABC, abstractmethod
from collections.abc import Awaitable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal

import httpx

from ..models import ContentItem

URL_IS_FALLBACK_KEY = "url_is_fallback"
FetchStatus = Literal["success", "empty", "partial_failure", "failure"]


def describe_error(error: Exception) -> str:
    return f"{type(error).__name__}: {error}"


@dataclass
class FetchResult:
    """An empty response still counts as a reachable target."""

    items: list[ContentItem] = field(default_factory=list)
    failures: dict[str, str] = field(default_factory=dict)
    successful: int = 0

    @property
    def status(self) -> FetchStatus:
        if self.failures:
            if self.successful or self.items:
                return "partial_failure"
            return "failure"
        return "success" if self.items else "empty"

    def fail(self, source: str, error: Exception) -> None:
        self.failures[source] = describe_error(error)

    async def collect(self, source: str, request: Awaitable[list[ContentItem]]) -> None:
        try:
            batch = await request
            self.items.extend(batch)
        except Exception as error:
            self.fail(source, error)
        else:
            self.successful += 1


class BaseScraper(ABC):
    """Adapters borrow the client's connection pool for the duration of a run."""

    def __init__(self, config: dict, http_client: httpx.AsyncClient):
        self.config = config
        self.client = http_client

    @abstractmethod
    async def fetch(self, since: datetime) -> FetchResult:
        """Return items in the collection window and target-level diagnostics."""

    def _generate_id(self, source_type: str, subtype: str, native_id: str) -> str:
        return f"{source_type}:{subtype}:{native_id}"
