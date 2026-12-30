"""Timeline, keyword and discussion retrieval using the configured Apify actor."""

import asyncio
import logging
import os
import time
from collections.abc import Callable
from datetime import datetime
from html import unescape
from urllib.parse import quote

import httpx
from rich.markup import escape

from ..common.datetime import ensure_utc
from ..models import Comment, ContentItem, SourceType, TwitterConfig
from ..processing.content import comment_identity
from .base import BaseScraper, FetchResult
from .social import count_or_zero, post_timestamp, tweet_title

logger = logging.getLogger(__name__)
_APIFY_BASE = "https://api.apify.com/v2"
_POLL_INTERVAL = 3.0
_MAX_WAIT = 180


def _authorization(token: str) -> dict[str, str]:
    # Keeping the token out of the request URL also protects HTTP access logs.
    return {"Authorization": f"Bearer {token}"}


def _account_handle(row: dict) -> str:
    user = row["user"] if isinstance(row.get("user"), dict) else {}
    for source in (user, row):
        for field in ("screen_name", "username", "handle"):
            value = source.get(field)
            if isinstance(value, str) and (handle := value.strip().lstrip("@")):
                return handle
    return "unknown"


def _query(limit: int, *, users: list[str] | None = None, search: str = "") -> dict:
    request = {"search_sort": "Latest", "max_items": max(100, limit)}
    if users is not None:
        request.update(source_mode="profiles", profile_urls=users)
    else:
        request.update(source_mode="search", search_query=search)
    return request


async def expand_twitter_discussions(
    items: list[ContentItem],
    config: TwitterConfig | None,
    *,
    icons: dict[str, str],
    log: Callable[[str], None] | None = None,
) -> list[ContentItem]:
    """Charge each attempt against the budget, including failures and duplicates."""
    if not (config and config.enabled and config.mode == "apify" and config.fetch_reply_text):
        return []
    eligible = [item for item in items if item.source_type == SourceType.TWITTER]
    selected = eligible[:max(0, config.max_tweets_to_expand)]
    if not selected:
        return []

    changed = []
    icon = icons.get("discussion", "")
    if log:
        log(f"{icon} Fetching reply text for {len(selected)} Twitter items...")
    async with httpx.AsyncClient() as client:
        scraper = TwitterScraper(config, client)
        for item in selected:
            try:
                replies = await scraper.fetch_replies_for_item(item)
                before = len(item.comments)
                updated = scraper.append_discussion_content(item, replies)
            except Exception as error:
                if log:
                    reason = str(error)
                    token = os.getenv(config.apify_token_env)
                    if token:
                        reason = reason.replace(token, "[redacted]")
                    log(escape(f"Reply fetch failed for {item.id}: {reason}"))
                continue
            if updated:
                changed.append(item)
                if log:
                    added = len(item.comments) - before
                    log(f"   {icon} {added} replies added to: {escape(item.title)}")
    return changed


class TwitterScraper(BaseScraper):
    def __init__(self, config: TwitterConfig, http_client: httpx.AsyncClient):
        super().__init__(config, http_client)

    async def fetch(self, since: datetime) -> FetchResult:
        config = self.config
        result = FetchResult()
        if not config.enabled:
            return result

        users = [name for u in config.users if (name := u.strip().lstrip("@"))]
        jobs: list[tuple[str, dict]] = []
        if users:
            jobs.append(("profiles", _query(config.fetch_limit, users=users)))
        for phrase in config.keywords:
            term = phrase.strip()
            if term:
                jobs.append((f"search:{term}", _query(config.fetch_limit, search=term)))
        if not jobs:
            return result
        token = os.getenv(config.apify_token_env, "").strip()
        if not token:
            result.fail("credentials", ValueError(f"Missing environment variable: {config.apify_token_env}"))
            return result

        # Keep actor runs sequential so one configuration cannot create a burst of paid work.
        for label, payload in jobs:
            await result.collect(label, self._collect_from_payload(token, payload, since))
        unique = {}
        for item in result.items:
            unique.setdefault(item.id, item)
        result.items = list(unique.values())
        return result

    async def _collect_from_payload(self, token: str, payload: dict, since: datetime) -> list[ContentItem]:
        run_id, dataset = await self._start_run_with_payload(token, payload)
        if not run_id or not dataset:
            raise RuntimeError("Failed to start Apify run")
        if not await self._wait_for_run(token, run_id):
            raise RuntimeError("Apify run failed or timed out")
        rows = await self._fetch_dataset(token, dataset)
        return [item for row in rows if (item := self._parse_item(row, since)) is not None]

    async def _start_run_with_payload(self, token: str, payload: dict) -> tuple[str | None, str | None]:
        actor = quote(self.config.actor_id.replace("/", "~"), safe="")
        try:
            response = await self.client.post(
                f"{_APIFY_BASE}/acts/{actor}/runs",
                headers=_authorization(token), json=payload, timeout=30,
            )
            response.raise_for_status()
            data = response.json()["data"]
            run, dataset = data["id"], data["defaultDatasetId"]
            if run and dataset:
                return str(run), str(dataset)
        except (httpx.HTTPError, KeyError, TypeError, ValueError):
            raise RuntimeError("Failed to start Apify run") from None
        return None, None

    async def _start_run(self, token: str, users: list[str]) -> tuple[str | None, str | None]:
        payload = _query(self.config.fetch_limit, users=users)
        return await self._start_run_with_payload(token, payload)

    async def _wait_for_run(self, token: str, run_id: str) -> bool:
        endpoint = f"{_APIFY_BASE}/actor-runs/{quote(run_id, safe='')}"
        deadline = time.monotonic() + _MAX_WAIT
        # The HTTP timeout is per operation. A separate timer caps the whole poll loop.
        try:
            async with asyncio.timeout(_MAX_WAIT):
                while (remaining := deadline - time.monotonic()) > 0:
                    try:
                        response = await self.client.get(
                            endpoint, timeout=min(10.0, remaining), headers=_authorization(token)
                        )
                        response.raise_for_status()
                        state = response.json()["data"]["status"]
                    except (httpx.HTTPError, KeyError, TypeError, ValueError) as error:
                        reason = type(error).__name__
                        if isinstance(error, httpx.HTTPStatusError):
                            reason = f"HTTP {error.response.status_code}"
                        logger.warning("Error polling Apify run %s: %s", run_id, reason)
                    else:
                        if state == "SUCCEEDED":
                            return time.monotonic() <= deadline
                        if state in ("FAILED", "ABORTED", "TIMED-OUT"):
                            return False
                    delay = min(_POLL_INTERVAL, deadline - time.monotonic())
                    if delay > 0:
                        await asyncio.sleep(delay)
        except TimeoutError:
            return False
        return False

    async def _fetch_dataset(self, token: str, dataset_id: str) -> list:
        endpoint = f"{_APIFY_BASE}/datasets/{quote(dataset_id, safe='')}/items"
        try:
            response = await self.client.get(endpoint, headers=_authorization(token), timeout=30)
            response.raise_for_status()
            data = response.json()
            if isinstance(data, list):
                return data
        except (httpx.HTTPError, ValueError):
            raise RuntimeError("Failed to fetch Apify dataset") from None
        raise RuntimeError("Failed to fetch Apify dataset")

    async def fetch_replies_for_item(self, item: ContentItem) -> list[Comment]:
        conversation = item.metadata.get("conversation_id")
        limit = self.config.max_replies_per_tweet
        if not self.config.fetch_reply_text or not conversation or limit <= 0:
            return []
        token = os.getenv(self.config.apify_token_env, "").strip()
        if not token:
            return []
        payload = _query(5 * limit, search=f"conversation_id:{conversation}")
        run, dataset = await self._start_run_with_payload(token, payload)
        if not run or not dataset or not await self._wait_for_run(token, run):
            return []
        rows = await self._fetch_dataset(token, dataset)
        return self._extract_reply_comments(item, rows, limit)

    def _extract_reply_comments(self, item: ContentItem, rows: list, max_replies: int) -> list[Comment]:
        owner = str(item.metadata.get("screen_name") or item.author or "").lstrip("@").casefold()
        original = str(item.metadata.get("tweet_id") or "")
        comments = []
        for row in rows:
            if not isinstance(row, dict) or not isinstance(row.get("text"), str):
                continue
            text = unescape(row["text"]).strip()
            raw_id = str(row.get("id") or "").removeprefix("tweet-")
            if not text or (original and raw_id == original):
                continue
            author = _account_handle(row)
            likes = count_or_zero(row.get("favorite_count"))
            if author.casefold() == owner or likes < self.config.reply_min_likes:
                continue
            comments.append(Comment(
                author=author, text=text[:280], score=likes,
                replies=count_or_zero(row.get("reply_count")), source_type=SourceType.TWITTER,
            ))
        comments.sort(key=lambda c: 2 * (c.score or 0) + (c.replies or 0), reverse=True)
        return comments[:max(0, max_replies)]

    @staticmethod
    def append_discussion_content(item: ContentItem, replies: list[Comment]) -> bool:
        known = {comment_identity(entry) for entry in item.comments}
        start = len(item.comments)
        for reply in replies:
            key = comment_identity(reply)
            if key not in known:
                item.comments.append(reply)
                known.add(key)
        return len(item.comments) > start

    def _parse_item(self, item: dict, since: datetime) -> ContentItem | None:
        if not isinstance(item, dict) or item.get("noResults"):
            return None
        raw_id = str(item.get("id") or "")
        key = raw_id[6:] if raw_id.startswith("tweet-") else str(item.get("id_str") or raw_id)
        body = item.get("full_text") or item.get("text")
        moment = post_timestamp(item.get("created_at"))
        if not key or not isinstance(body, str) or not body or not moment or moment < ensure_utc(since):
            return None

        user = item["user"] if isinstance(item.get("user"), dict) else {}
        name = _account_handle(item)
        text = unescape(body)
        metadata = {
            "tweet_id": key,
            "screen_name": name,
            "conversation_id": str(item.get("conversation_id") or key),
            "category": self.config.category,
            "is_reply": item.get("is_reply", False),
            "in_reply_to_status_id": item.get("in_reply_to_status_id"),
            "in_reply_to_screen_name": item.get("in_reply_to_screen_name"),
            "view_count": item.get("view_count"),
        }
        for field in ("favorite_count", "retweet_count", "reply_count"):
            metadata[field] = item.get(field, 0)
        try:
            return ContentItem(
                id=self._generate_id("twitter", "tweet", key),
                source_type=SourceType.TWITTER,
                title=tweet_title(name, text),
                url=item.get("url") or f"https://twitter.com/{name}/status/{key}",
                author=user.get("name") or name,
                content=text, published_at=moment,
                profile=self.config.profile, metadata=metadata,
            )
        except ValueError:
            return None
