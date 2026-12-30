"""Fetch a bounded public page and parse it locally on a worker thread."""

import asyncio
import codecs
import logging

import httpx
from bs4.dammit import EncodingDetector

from ..common.url_security import DEFAULT_MAX_ARTICLE_BYTES, safe_request
from ..models import TrafilaturaExtractorConfig
from .base import BaseExtractor

logger = logging.getLogger(__name__)
MAX_ARTICLE_BYTES = DEFAULT_MAX_ARTICLE_BYTES
ARTICLE_HEADERS = {
    "Accept": "text/html,application/xhtml+xml,*/*",
    "Accept-Language": "en-US,en;q=0.9",
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/135.0.0.0 Safari/537.36"
    ),
}

# Publishers frequently use a narrow charset label for a compatible extension.
_SUPERSETS = {
    "ascii": "utf-8",
    "big5": "big5hkscs",
    "euc_kr": "cp949",
    "gb2312": "gb18030",
    "iso8859-1": "cp1252",
    "shift_jis": "cp932",
}


def _page_encoding(body: bytes, header: str | None) -> str:
    # UTF-32 LE starts with the same pair of bytes as UTF-16 LE.
    if body.startswith((codecs.BOM_UTF32_LE, codecs.BOM_UTF32_BE)):
        return "utf-32"
    if body.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return "utf-16"
    if body.startswith(codecs.BOM_UTF8):
        return "utf-8-sig"

    label = header or EncodingDetector.find_declared_encoding(body, is_html=True)
    if not label:
        return "utf-8"
    encoding = codecs.lookup(label).name
    if not header and encoding.startswith(("utf-16", "utf-32")):
        # A readable ASCII meta tag cannot have come from a wide-character page.
        return "utf-8"
    return _SUPERSETS.get(encoding, encoding)


def _decode_page(response: httpx.Response) -> str:
    body = response.content
    try:
        encoding = _page_encoding(body, response.charset_encoding)
        return body.decode(encoding, errors="replace")
    except (LookupError, ValueError, TypeError):
        return body.decode("utf-8", errors="replace")


class TrafilaturaExtractor(BaseExtractor):
    def __init__(self, config: TrafilaturaExtractorConfig):
        self._config = config

    def _read(self, response: httpx.Response) -> str | None:
        import trafilatura

        article = trafilatura.extract(
            _decode_page(response),
            favor_recall=self._config.favor_recall,
            favor_precision=self._config.favor_precision,
        )
        return article if isinstance(article, str) and article.strip() else None

    async def extract(self, url: str, client: httpx.AsyncClient) -> str | None:
        try:
            page = await safe_request(
                client, "GET", url, headers=ARTICLE_HEADERS, max_bytes=MAX_ARTICLE_BYTES
            )
            page.raise_for_status()
            return await asyncio.to_thread(self._read, page)
        except Exception as exc:
            # An unavailable parser or a rejected URL should leave the RSS text intact.
            logger.warning("Local article extraction failed (%s)", type(exc).__name__)
            return None
