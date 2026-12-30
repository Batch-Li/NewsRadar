"""Public Bluesky timelines and search, normalized to AT post identities."""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime
from itertools import islice
from typing import Any

import httpx
from pydantic import ValidationError

from .. import __version__
from ..common.datetime import ensure_utc, parse_timestamp
from ..common.links import http_link
from ..common.retry import retry_delay_within_budget
from ..models import (
    BlueskyConfig,
    BlueskyKeywordConfig,
    BlueskyUserConfig,
    ContentItem,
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
AUTHOR_FEED_XRPC = "xrpc/app.bsky.feed.getAuthorFeed"
SEARCH_POSTS_XRPC = "xrpc/app.bsky.feed.searchPosts"
POST_URL_BASE = "https://bsky.app"
DEFAULT_API_BASE = "https://public.api.bsky.app"
SEARCH_API_BASE = "https://api.bsky.app"
USER_AGENT = f"Mozilla/5.0 (compatible; NewsRadar/{__version__})"
MAX_PAGE_LIMIT = 100
MAX_RETRY_AFTER_SEC = 60
Target = BlueskyUserConfig | BlueskyKeywordConfig


def _object(value: Any) -> dict:
    return value if isinstance(value, dict) else {}


def _text(value: Any) -> str:
    return value.strip() if isinstance(value, str) else ""


def _objects(values: Any):
    if isinstance(values, list):
        yield from (value for value in values if isinstance(value, dict))


class BlueskyScraper(BaseScraper):
    SOURCE_TYPE = SourceType.BLUESKY

    def __init__(self, config: BlueskyConfig, http_client: httpx.AsyncClient):
        super().__init__(config.model_dump(), http_client)
        self.bluesky_config = config

    async def fetch(self, since: datetime) -> FetchResult:
        settings = self.bluesky_config
        if not settings.enabled:
            return FetchResult()
        requests: list[FeedRequest] = []
        for target in (*settings.users, *settings.keywords):
            if not target.enabled:
                continue
            if isinstance(target, BlueskyKeywordConfig):
                name = target.query.strip()
                label = f"search:{name}"
            else:
                name = label = target.handle
            if name:
                requests.append((label, self._fetch_target(target, ensure_utc(since))))
        return await collect_feeds(requests)

    async def _fetch_target(self, cfg: Target, since: datetime) -> list[ContentItem]:
        if cfg.fetch_limit <= 0:
            return []
        api = self.bluesky_config.api_base.rstrip("/")
        params: dict[str, Any] = {"limit": min(MAX_PAGE_LIMIT, cfg.fetch_limit)}
        if isinstance(cfg, BlueskyUserConfig):
            method, field = AUTHOR_FEED_XRPC, "feed"
            params["actor"] = cfg.handle
            params["filter"] = "posts_no_replies" if cfg.exclude_replies else "posts_with_replies"
        else:
            method, field = SEARCH_POSTS_XRPC, "posts"
            if api == DEFAULT_API_BASE:
                api = SEARCH_API_BASE
            stamp = ensure_utc(since).isoformat(timespec="milliseconds")
            params.update(q=cfg.query.strip(), sort=cfg.sort, since=stamp.replace("+00:00", "Z"))
            if cfg.lang:
                params["lang"] = cfg.lang

        response = await self._get_json(method, params, api_base=api)
        entries = response.get(field)
        if not isinstance(entries, list):
            raise TypeError(f"Bluesky returned invalid {field}")
        parsed = (self._parse_entry(entry, since, cfg) for entry in entries)
        return list(islice(filter(None, parsed), cfg.fetch_limit))

    def _parse_entry(self, entry: Any, since: datetime, cfg: Target) -> ContentItem | None:
        # Search returns a post view directly. An author feed wraps the same view
        # with information about how it appeared in the timeline.
        wrapper = _object(entry)
        view = _object(wrapper.get("post", wrapper))
        record = _object(view.get("record"))
        reason = _object(wrapper.get("reason"))
        shared = _text(reason.get("$type")).endswith("reasonRepost")
        if isinstance(cfg, BlueskyUserConfig):
            if shared and cfg.exclude_reposts:
                return None
            if cfg.exclude_replies and record.get("reply") is not None:
                return None

        original = parse_timestamp(record.get("createdAt") or view.get("indexedAt"))
        reposted = parse_timestamp(reason.get("indexedAt")) if shared else None
        published = reposted or original
        uri = _text(view.get("uri"))
        key = uri.rstrip("/").rpartition("/")[2]
        likes = count_or_zero(view.get("likeCount"))
        if not key or likes < cfg.min_likes or not published or published < ensure_utc(since):
            return None

        author = _object(view.get("author"))
        handle = _text(author.get("handle")) or _text(author.get("did")) or "unknown"
        display = _text(author.get("displayName"))
        metadata = {
            "handle": handle,
            "likes": likes,
            "reposts": count_or_zero(view.get("repostCount")),
            "replies": count_or_zero(view.get("replyCount")),
        }
        if display:
            metadata["display_name"] = display
        if isinstance(cfg, BlueskyKeywordConfig):
            metadata["query"] = cfg.query.strip()
        if shared:
            metadata.update(repost_metadata(original, reposted))

        embed = view.get("embed")
        card = self._external_embed(embed) or {}
        link = _text(card.get("uri"))
        if link:
            metadata["external_url"] = link
        quote = self._quoted_text(embed) or ""
        body = self._append_missing_links(_text(record.get("text")), record.get("facets"), link)
        title = post_title(body, _text(card.get("title")) or quote)
        if not title:
            return None
        sections = (body, card_text(card, link), quote)
        try:
            return ContentItem(
                id=self._generate_id(self.SOURCE_TYPE.value, "post", uri.removeprefix("at://")),
                source_type=self.SOURCE_TYPE,
                url=f"{POST_URL_BASE}/profile/{handle}/post/{key}",
                author=display or handle,
                title=title,
                content="\n\n".join(filter(None, sections)),
                metadata=metadata,
                published_at=published,
                profile=cfg.profile or self.bluesky_config.profile,
            )
        except ValidationError:
            logger.debug("Skipping invalid Bluesky post")
            return None

    async def _get_json(
        self, xrpc_path: str, params: dict[str, Any], *, api_base: str
    ) -> dict[str, Any]:
        endpoint = f"{api_base.rstrip('/')}/{xrpc_path.lstrip('/')}"
        headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
        for attempt in range(2):
            response = await self.client.get(
                endpoint, params=params, headers=headers, follow_redirects=True
            )
            if attempt or response.status_code != 429:
                break
            wait = retry_delay_within_budget(
                response.headers.get("Retry-After"), budget=MAX_RETRY_AFTER_SEC
            )
            if wait is None:
                break
            await asyncio.sleep(wait)
        response.raise_for_status()
        result = response.json()
        if not isinstance(result, dict):
            raise TypeError("Bluesky returned an invalid response")
        return result

    @staticmethod
    def _external_embed(embed: Any) -> dict | None:
        view = _object(embed)
        for container in (view, _object(view.get("media"))):
            external = container.get("external")
            if isinstance(external, dict):
                return external
        return None

    @staticmethod
    def _quoted_text(embed: Any) -> str | None:
        outer = _object(_object(embed).get("record"))
        quoted = _object(outer.get("record", outer))
        return _text(_object(quoted.get("value")).get("text")) or None

    @staticmethod
    def _append_missing_links(text: str, facets: Any, card_url: str = "") -> str:
        seen = {card_url}
        lines = [text] if text else []
        for facet in _objects(facets):
            for feature in _objects(facet.get("features")):
                if feature.get("$type") != "app.bsky.richtext.facet#link":
                    continue
                url = http_link(feature.get("uri"))
                if url and url not in seen and url not in text:
                    lines.append(url)
                    seen.add(url)
        return "\n".join(lines)
