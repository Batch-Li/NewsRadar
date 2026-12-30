"""Article readers share the caller's HTTP connection pool."""

import logging
import os
from abc import ABC, abstractmethod

import httpx

from ..common.url_security import validate_http_url


class BaseExtractor(ABC):
    @abstractmethod
    async def extract(self, url: str, client: httpx.AsyncClient) -> str | None:
        """Return the article, or None to keep the source's own text."""


async def _request_document(
    client: httpx.AsyncClient,
    url: str,
    *,
    endpoint: str,
    api_key_env: str,
    payload: dict,
    timeout: float,
    logger: logging.Logger,
) -> object:
    """Send a single authenticated request. Keep page data out of diagnostics."""
    token = os.getenv(api_key_env, "").strip()
    if not token:
        logger.warning("Article extraction skipped because %s is unset", api_key_env)
        return None
    try:
        validate_http_url(url)
        response = await client.post(
            endpoint,
            json=payload,
            headers={"Authorization": f"Bearer {token}"},
            follow_redirects=False,
            timeout=timeout,
        )
        response.raise_for_status()
        return response.json()
    except (httpx.HTTPError, ValueError, RuntimeError) as exc:
        logger.warning("Article service request failed (%s)", type(exc).__name__)
        return None
