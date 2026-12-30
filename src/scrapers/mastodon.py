"""Public Mastodon timelines, including remote accounts and boosts."""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime
from typing import Any
from urllib.parse import quote

import httpx
from pydantic import ValidationError

from .. import __version__
from ..common.datetime import ensure_utc, parse_timestamp
from ..common.html import html_to_text
from ..common.retry import retry_delay_within_budget
from ..models import (
    ContentItem,
    MastodonAccountConfig,
    MastodonConfig,
    MastodonHashtagConfig,
    SourceType,
)
from .base import BaseScraper, FetchResult
from .social import (
    FeedRequest,
    card_text,
    collect_feeds,
    count_or_zero,
    post_title,
    repost_metadata,
)

logger = logging.getLogger(__name__)
USER_AGENT = f"Mozilla/5.0 (compatible; NewsRadar/{__version__})"
MAX_RETRY_AFTER_SEC = 60
Target = MastodonAccountConfig | MastodonHashtagConfig


def _field(record: Any, key: str) -> str:
    if not isinstance(record, dict):
        return ""
    return str(record.get(key) or "").strip()


def _timeline_text(status: dict, poll: str) -> tuple[str, str, str]:
    text = html_to_text(_field(status, "content"))
    warning = _field(status, "spoiler_text")
    card = status.get("card")
    link = _field(card, "url")
    heading = post_title(text, warning or _field(card, "title") or poll)
    blocks = [
        f"CW: {warning}" if warning else "",
        text,
        card_text(card, link) if isinstance(card, dict) else "",
        poll,
    ]
    return heading, "\n\n".join(filter(None, blocks)), link


class MastodonScraper(BaseScraper):
    SOURCE_TYPE = SourceType.MASTODON

    def __init__(self, config: MastodonConfig, http_client: httpx.AsyncClient):
        super().__init__(config.model_dump(), http_client)
        self.mastodon_config = config

    async def fetch(self, since: datetime) -> FetchResult:
        settings = self.mastodon_config
        if not settings.enabled:
            return FetchResult()
        requests: list[FeedRequest] = []
        start = ensure_utc(since)
        for account in settings.accounts:
            if not account.enabled or not account.acct:
                continue
            name, host = account.resolve(settings.default_instance)
            label = f"@{name} via {host}" if "@" in name else f"@{name}@{host}"
            requests.append((label, self._fetch_account(account, host, start)))
        for tag in settings.hashtags:
            if tag.enabled and tag.tag:
                host = tag.instance or settings.default_instance
                requests.append((f"#{tag.tag}@{host}", self._fetch_hashtag(tag, host, start)))
        return await collect_feeds(requests)

    async def _fetch_account(
        self, cfg: MastodonAccountConfig, instance: str, since: datetime
    ) -> list[ContentItem]:
        endpoint = f"https://{instance}/api/v1/accounts"
        address, _ = cfg.resolve(instance)
        lookup = await self._get_json(f"{endpoint}/lookup", {"acct": address})
        account_id = _field(lookup, "id")
        if not account_id:
            raise TypeError("Mastodon returned an invalid account")
        params = {
            "limit": cfg.fetch_limit,
            "exclude_replies": cfg.exclude_replies,
            "exclude_reblogs": cfg.exclude_reblogs,
        }
        url = f"{endpoint}/{quote(account_id, safe='')}/statuses"
        return self._parse_statuses(await self._get_json(url, params), cfg, instance, since)

    async def _fetch_hashtag(
        self, cfg: MastodonHashtagConfig, instance: str, since: datetime
    ) -> list[ContentItem]:
        url = f"https://{instance}/api/v1/timelines/tag/{quote(cfg.tag, safe='')}"
        params = {"limit": cfg.fetch_limit}
        if cfg.local:
            params["local"] = True
        return self._parse_statuses(await self._get_json(url, params), cfg, instance, since)

    def _parse_statuses(
        self, payload: Any, cfg: Target, instance: str, since: datetime
    ) -> list[ContentItem]:
        if not isinstance(payload, list):
            raise TypeError("Mastodon returned invalid statuses")
        accepted = []
        for entry in payload:
            item = self._parse_status(entry, cfg, instance, since)
            if item is not None:
                accepted.append(item)
                if len(accepted) == cfg.fetch_limit:
                    break
        return accepted

    def _parse_status(
        self, entry: Any, cfg: Target, instance: str, since: datetime
    ) -> ContentItem | None:
        if not isinstance(entry, dict) or (cfg.exclude_replies and entry.get("in_reply_to_id")):
            return None
        when = parse_timestamp(entry.get("created_at"))
        if when is None or when < ensure_utc(since):
            return None

        # A boost contributes the timeline date, while identity and engagement
        # are those of the status as seen by the queried server.
        boosted = isinstance(entry.get("reblog"), dict)
        if boosted and isinstance(cfg, MastodonAccountConfig) and cfg.exclude_reblogs:
            return None
        status = entry["reblog"] if boosted else entry
        native_id = _field(status, "id")
        url = _field(status, "url") or _field(status, "uri")
        language = _field(status, "language")
        if not native_id or not url:
            return None
        if cfg.language and cfg.language.strip().casefold() != language.casefold():
            return None

        counts = {
            key: count_or_zero(status.get(f"{key}_count"))
            for key in ("favourites", "reblogs", "replies")
        }
        if counts["favourites"] < cfg.min_favourites:
            return None

        heading, body, link = _timeline_text(status, self._poll_options(status.get("poll")))
        if not heading:
            return None
        account = status.get("account")
        address = (_field(account, "acct") or _field(account, "username")).lstrip("@")
        name = _field(account, "display_name")
        details = {
            "instance": instance,
            "language": language,
            "acct": address,
            "display_name": name,
            "category": cfg.category,
            "card_url": link,
        }
        if isinstance(cfg, MastodonHashtagConfig):
            details["hashtag"] = cfg.tag
        if boosted:
            details.update(repost_metadata(parse_timestamp(status.get("created_at")), when))
        metadata = {key: value for key, value in details.items() if value}
        metadata.update(counts)
        try:
            return ContentItem(
                source_type=self.SOURCE_TYPE,
                id=self._generate_id(self.SOURCE_TYPE.value, "status", f"{instance}/{native_id}"),
                profile=cfg.profile,
                url=url,
                title=heading,
                content=body,
                author=name or address or None,
                published_at=when,
                metadata=metadata,
            )
        except ValidationError:
            logger.debug("Skipping invalid Mastodon status")
            return None

    async def _get_json(self, url: str, params: dict[str, Any]) -> Any:
        async def request() -> httpx.Response:
            return await self.client.get(
                url,
                params=params,
                headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
                follow_redirects=True,
            )

        response = await request()
        if response.status_code == 429:
            seconds = retry_delay_within_budget(
                response.headers.get("Retry-After"), budget=MAX_RETRY_AFTER_SEC
            )
            if seconds is not None:
                await asyncio.sleep(seconds)
                response = await request()
        response.raise_for_status()
        return response.json()

    @staticmethod
    def _poll_options(poll: Any) -> str:
        options = poll.get("options") if isinstance(poll, dict) else None
        if not isinstance(options, list):
            return ""
        return "\n".join(filter(None, (_field(choice, "title") for choice in options)))
