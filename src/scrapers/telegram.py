"""Read public Telegram web previews and preserve message attribution."""

import asyncio
import logging
from datetime import datetime

import httpx
from bs4 import BeautifulSoup, Tag
from pydantic import HttpUrl, ValidationError

from .. import __version__
from ..common.datetime import ensure_utc, parse_timestamp
from ..common.retry import retry_delay_within_budget
from ..models import ContentItem, SourceType, TelegramChannelConfig, TelegramConfig
from .base import BaseScraper, FetchResult
from .social import post_title

logger = logging.getLogger(__name__)
TELEGRAM_LINK_BASE = "https://telegram.me"
TELEGRAM_WEB_BASES = ("https://telegram.me/s", "https://telegram.dog/s", "https://t.me/s")
USER_AGENT = f"Mozilla/5.0 (compatible; NewsRadar/{__version__})"
_PREVIEW_HOSTS = frozenset(HttpUrl(url).host for url in TELEGRAM_WEB_BASES)


def _article_url(body: Tag) -> HttpUrl | None:
    for anchor in body.select("a[href]"):
        try:
            candidate = HttpUrl(anchor["href"])
        except ValidationError:
            continue
        if candidate.host not in _PREVIEW_HOSTS:
            return candidate
    return None


class TelegramScraper(BaseScraper):
    def __init__(self, config: TelegramConfig, http_client: httpx.AsyncClient):
        super().__init__(config.model_dump(), http_client)
        self.telegram_config = config

    async def fetch(self, since: datetime) -> FetchResult:
        result = FetchResult()
        if self.telegram_config.enabled:
            for channel in self.telegram_config.channels:
                if channel.enabled:
                    await result.collect(channel.channel, self._fetch_channel(channel, ensure_utc(since)))
        return result

    async def _preview(self, url: str) -> str:
        options = {
            "headers": {"User-Agent": USER_AGENT},
            "follow_redirects": True,
            "timeout": 120.0,
        }
        page = await self.client.get(url, **options)
        if page.status_code == 429:
            delay = retry_delay_within_budget(page.headers.get("Retry-After"))
            if delay is not None:
                await asyncio.sleep(delay)
                page = await self.client.get(url, **options)
        page.raise_for_status()
        return page.text

    async def _fetch_channel(self, cfg: TelegramChannelConfig, since: datetime) -> list[ContentItem]:
        error = None
        for origin in TELEGRAM_WEB_BASES:
            try:
                html = await self._preview(f"{origin}/{cfg.channel}")
            except httpx.HTTPError as exc:
                logger.warning("Telegram preview failed via %s (%s)", origin, type(exc).__name__)
                error = exc
                continue
            return self._parse_channel_html(html, cfg, since)
        raise RuntimeError(
            f"All Telegram endpoints failed for {cfg.channel}: {type(error).__name__}: {error}"
        ) from error

    def _parse_channel_html(
        self, html: str, cfg: TelegramChannelConfig, since: datetime
    ) -> list[ContentItem]:
        document = BeautifulSoup(html, "html.parser")
        messages = document.select("div.tgme_widget_message")
        if not messages and document.select_one(".tgme_page"):
            raise ValueError("Telegram returned a landing page. Use a public channel with a web preview.")
        # The preview lists the oldest messages first. Apply the inspection
        # limit before parsing so media-only messages count toward the cap.
        return [
            item
            for message in messages[-cfg.fetch_limit:]
            if (item := self._parse_message(message, cfg, since)) is not None
        ]

    def _parse_message(
        self, msg_el: Tag, cfg: TelegramChannelConfig, since: datetime
    ) -> ContentItem | None:
        key = msg_el.get("data-post", "").rpartition("/")[2]
        stamp = msg_el.select_one("time[datetime]")
        published = parse_timestamp(stamp["datetime"]) if stamp else None
        if not key or not published or published < ensure_utc(since):
            return None

        # Reply previews share the generic text class with the message itself.
        body = msg_el.select_one("div.tgme_widget_message_text.js-message_text")
        if body is None:
            return None
        for line_break in body.find_all("br"):
            line_break.replace_with("\n")
        content = body.get_text().strip()
        if not content:
            return None
        first_paragraph = content.partition("\n\n")[0].replace("\n", " ")
        permalink = f"{TELEGRAM_LINK_BASE}/{cfg.channel}/{key}"
        try:
            return ContentItem(
                id=self._generate_id(SourceType.TELEGRAM.value, cfg.channel, key),
                source_type=SourceType.TELEGRAM,
                url=_article_url(body) or permalink,
                author=cfg.channel,
                title=post_title(first_paragraph, cjk_only=True),
                content=content,
                published_at=published,
                profile=cfg.profile,
                metadata={"msg_url": permalink, "channel": cfg.channel, "category": cfg.category},
            )
        except ValidationError:
            logger.debug("Skipping invalid Telegram message")
            return None
