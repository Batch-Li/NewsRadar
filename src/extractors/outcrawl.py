"""Browser-rendered articles from Outcrawl."""

import logging

import httpx

from ..models import OutcrawlExtractorConfig
from .base import BaseExtractor, _request_document

logger = logging.getLogger(__name__)
OUTCRAWL_SCRAPE_URL = "https://api.outcrawl.ai/v1/scrape"
_SCRAPE_TIMEOUT_S = 65.0


class OutcrawlExtractor(BaseExtractor):
    def __init__(self, config: OutcrawlExtractorConfig):
        self._config = config

    async def extract(self, url: str, client: httpx.AsyncClient) -> str | None:
        data = await _request_document(
            client, url,
            endpoint=OUTCRAWL_SCRAPE_URL,
            api_key_env=self._config.api_key_env,
            timeout=_SCRAPE_TIMEOUT_S,
            payload={
                "formats": ["markdown"],
                "onlyMainContent": self._config.only_main_content,
                "url": url,
            },
            logger=logger,
        )
        match data:
            case {"markdown": str(article)} if article.strip():
                return article
        return None
