"""Read the Markdown document returned by Firecrawl's scrape endpoint."""

import logging

import httpx

from ..models import FirecrawlExtractorConfig
from .base import BaseExtractor, _request_document

logger = logging.getLogger(__name__)
FIRECRAWL_SCRAPE_URL = "https://api.firecrawl.dev/v2/scrape"
_SCRAPE_TIMEOUT_MS = 60_000


class FirecrawlExtractor(BaseExtractor):
    def __init__(self, config: FirecrawlExtractorConfig):
        self._config = config

    async def extract(self, url: str, client: httpx.AsyncClient) -> str | None:
        data = await _request_document(
            client, url,
            endpoint=FIRECRAWL_SCRAPE_URL,
            api_key_env=self._config.api_key_env,
            timeout=5 + _SCRAPE_TIMEOUT_MS / 1000,
            payload={
                "formats": ["markdown"],
                "integration": "_newsradar",
                "onlyMainContent": self._config.only_main_content,
                "timeout": _SCRAPE_TIMEOUT_MS,
                "url": url,
            },
            logger=logger,
        )
        match data:
            case {"success": True, "data": {"markdown": str(article)}} if article.strip():
                return article
        return None
