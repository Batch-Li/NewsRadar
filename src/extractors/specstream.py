"""Run a one-page Markdown extraction through SpecStream."""

import logging

import httpx

from ..models import SpecStreamExtractorConfig
from .base import BaseExtractor, _request_document

logger = logging.getLogger(__name__)
SPECSTREAM_EXTRACT_URL = "https://api.specstream.ai/v1/extract"
_EXTRACT_TIMEOUT_S = 35.0


class SpecStreamExtractor(BaseExtractor):
    def __init__(self, config: SpecStreamExtractorConfig):
        self._config = config

    async def extract(self, url: str, client: httpx.AsyncClient) -> str | None:
        data = await _request_document(
            client, url,
            endpoint=SPECSTREAM_EXTRACT_URL,
            api_key_env=self._config.api_key_env,
            timeout=_EXTRACT_TIMEOUT_S,
            payload={"format": "markdown", "urls": [url]},
            logger=logger,
        )
        match data:
            case {"data": {"results": [{"status": "ok", "text": str(article)}, *_]}}:
                if article.strip():
                    return article
        return None
