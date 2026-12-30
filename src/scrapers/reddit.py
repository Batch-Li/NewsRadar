"""Anonymous Reddit listings, with optional top-level discussion enrichment."""

import asyncio
import calendar
import io
import logging
import re
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any
from urllib.parse import urljoin, urlsplit

import feedparser
import httpx
from bs4 import BeautifulSoup
from pydantic import HttpUrl

from ..common.html import feed_field
from ..common.retry import retry_delay_within_budget
from ..models import (
    Comment,
    ContentItem,
    ProfileRoute,
    RedditConfig,
    RedditSubredditConfig,
    RedditUserConfig,
    SourceType,
)
from .base import BaseScraper, FetchResult
from .feed import validate_feed

logger = logging.getLogger(__name__)
REDDIT_BASE = "https://www.reddit.com"
OLD_REDDIT_BASE = "https://old.reddit.com"
USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/135.0.0.0 Safari/537.36"
)
REDDIT_HEADERS = {
    "User-Agent": USER_AGENT,
    "Accept-Language": "en-US,en;q=0.9",
    "Referer": REDDIT_BASE + "/",
    "Accept": "application/json,text/plain,*/*",
}
_HTML_HEADERS = {**REDDIT_HEADERS, "Accept": "text/html,application/xhtml+xml,*/*"}
_FEED_HEADERS = {**REDDIT_HEADERS, "Accept": "application/atom+xml,application/xml,text/xml,*/*"}
MAX_COMMENT_CONCURRENCY = 2


class RedditBlockedError(Exception):
    """A public listing could not be read anonymously."""


def _check_listing(response: httpx.Response) -> None:
    if response.url.path.rstrip("/") == "/login":
        raise RedditBlockedError("redirected to login")
    response.raise_for_status()


def _failure_reason(exc: Exception) -> str:
    if isinstance(exc, httpx.HTTPStatusError):
        return f"HTTP {exc.response.status_code}"
    if isinstance(exc, RedditBlockedError):
        return str(exc)
    return type(exc).__name__


def _period(cfg: RedditSubredditConfig) -> dict:
    return {"t": cfg.time_filter} if cfg.sort in ("top", "controversial") else {}


def _children(listing: Any, kind: str) -> list[dict]:
    if not isinstance(listing, dict) or not isinstance(listing.get("data"), dict):
        return []
    return [
        node["data"]
        for node in listing["data"].get("children") or ()
        if isinstance(node, dict) and node.get("kind") == kind and isinstance(node.get("data"), dict)
    ]


def _shorten(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[:limit - 3] + "..."


def _destination(permalink: str, target: str | None) -> HttpUrl:
    if target:
        try:
            return HttpUrl(urljoin(permalink, target))
        except (ValueError, TypeError):
            pass
    return HttpUrl(permalink)


def _top(comments: list[dict], limit: int) -> list[dict]:
    def score(row: dict) -> int:
        return RedditScraper._parse_int(row.get("score")) or 0

    eligible = (
        row for row in comments
        if row.get("body") and row.get("distinguished") != "moderator"
    )
    return sorted(eligible, key=score, reverse=True)[:limit]


class RedditScraper(BaseScraper):
    def __init__(self, config: RedditConfig, http_client: httpx.AsyncClient):
        super().__init__(config.model_dump(), http_client)
        self.reddit_config = config
        self._comment_semaphore = asyncio.Semaphore(MAX_COMMENT_CONCURRENCY)

    async def fetch(self, since: datetime) -> FetchResult:
        result = FetchResult()
        settings = self.reddit_config
        if settings.enabled:
            for community in settings.subreddits:
                if community.enabled:
                    await result.collect(
                        f"r/{community.subreddit}", self._fetch_subreddit(community, since)
                    )
            for user in settings.users:
                if user.enabled:
                    await result.collect(f"u/{user.username}", self._fetch_user(user, since))
        return result

    async def _get_with_retry(self, url: str, params: dict, headers: dict) -> httpx.Response:
        async def request() -> httpx.Response:
            return await self.client.get(url, params=params, headers=headers, follow_redirects=True)

        reply = await request()
        if reply.status_code == 429:
            delay = retry_delay_within_budget(reply.headers.get("Retry-After"))
            if delay is not None:
                await asyncio.sleep(delay)
                return await request()
        return reply

    async def _reddit_get(self, url: str, params: dict) -> Any:
        reply = await self._get_with_retry(url, params, REDDIT_HEADERS)
        if reply.status_code == 403:
            raise RedditBlockedError("HTTP 403")
        _check_listing(reply)
        return reply.json()

    async def _old_page(self, path: str, params: dict) -> str:
        page = await self.client.get(
            OLD_REDDIT_BASE + path, params=params, headers=_HTML_HEADERS, follow_redirects=True
        )
        _check_listing(page)
        return page.text

    async def _fetch_subreddit(
        self, cfg: RedditSubredditConfig, since: datetime
    ) -> list[ContentItem]:
        # A parsed listing may legitimately produce zero items after filtering.
        try:
            found = await self._fetch_subreddit_html(cfg, since)
            if found is not None:
                return found
            html_reason = "no posts found"
        except (httpx.HTTPError, RedditBlockedError) as exc:
            html_reason = _failure_reason(exc)

        source = f"r/{cfg.subreddit}"
        logger.debug("Reddit HTML for %s: %s", source, html_reason)
        try:
            data = await self._reddit_get(
                f"{REDDIT_BASE}/{source}/{cfg.sort}.json",
                {"limit": cfg.fetch_limit, "raw_json": 1, **_period(cfg)},
            )
        except RedditBlockedError as blocked:
            try:
                return await self._fetch_subreddit_rss(cfg, since)
            except (httpx.HTTPError, RedditBlockedError, ValueError) as exc:
                raise RedditBlockedError(
                    f"Anonymous Reddit access failed (HTML: {html_reason}; JSON: {blocked}; "
                    f"RSS: {_failure_reason(exc)}). Check whether the subreddit is public."
                ) from exc
        except httpx.HTTPError as exc:
            raise RedditBlockedError(
                f"Reddit listing failed (HTML: {html_reason}; JSON: {_failure_reason(exc)})"
            ) from exc
        return await self._process_posts(
            _children(data, "t3"), since, "subreddit", source, cfg.min_score, cfg.category, cfg.profile
        )

    async def _fetch_user(self, cfg: RedditUserConfig, since: datetime) -> list[ContentItem]:
        try:
            listing = await self._reddit_get(
                f"{REDDIT_BASE}/user/{cfg.username}/submitted.json",
                {"limit": cfg.fetch_limit, "sort": cfg.sort, "raw_json": 1},
            )
        except RedditBlockedError as blocked:
            try:
                return await self._fetch_user_html(cfg, since)
            except (httpx.HTTPError, RedditBlockedError) as exc:
                raise RedditBlockedError(
                    f"Anonymous Reddit access failed (JSON: {blocked}; HTML: {_failure_reason(exc)}). "
                    "Check whether the user profile is public."
                ) from exc
        return await self._process_posts(
            _children(listing, "t3"), since, "user", f"u/{cfg.username}", 0, cfg.category, cfg.profile
        )

    async def _fetch_subreddit_html(
        self, cfg: RedditSubredditConfig, since: datetime
    ) -> list[ContentItem] | None:
        source = f"r/{cfg.subreddit}"
        page = await self._old_page(f"/{source}/{cfg.sort}/", {"limit": cfg.fetch_limit, **_period(cfg)})
        posts = self._parse_old_reddit_posts(page, cfg.fetch_limit, cfg.subreddit)
        if not posts:
            return None
        return await self._process_posts(
            posts, since, "subreddit", source, cfg.min_score, cfg.category, cfg.profile
        )

    async def _fetch_user_html(self, cfg: RedditUserConfig, since: datetime) -> list[ContentItem]:
        page = await self._old_page(
            f"/user/{cfg.username}/submitted/", {"limit": cfg.fetch_limit, "sort": cfg.sort}
        )
        return await self._process_posts(
            self._parse_old_reddit_posts(page, cfg.fetch_limit),
            since, "user", f"u/{cfg.username}", 0, cfg.category, cfg.profile,
        )

    @staticmethod
    def _parse_int(value: Any) -> int | None:
        try:
            return int(str(value).replace(",", ""))
        except ValueError:
            return None

    @staticmethod
    def _parse_old_reddit_timestamp(thing: Any) -> float:
        try:
            return int(thing.get("data-timestamp", "")) / 1000
        except (TypeError, ValueError, OverflowError):
            pass
        clock = thing.select_one("time[datetime]")
        if clock:
            try:
                stamp = datetime.fromisoformat(clock["datetime"])
                if stamp.tzinfo is None:
                    stamp = stamp.replace(tzinfo=timezone.utc)
                return stamp.timestamp()
            except (ValueError, OverflowError, OSError):
                pass
        return 0

    @classmethod
    def _parse_comment_count(cls, thing: Any) -> int:
        anchor = thing.select_one("a.comments")
        if anchor:
            digits = re.search(r"[0-9][0-9,]*", anchor.get_text())
            if digits:
                return cls._parse_int(digits.group()) or 0
        return 0

    @staticmethod
    def _parse_flair(thing: Any) -> str | None:
        badge = thing.select_one(".linkflairlabel")
        if badge:
            return badge.get_text(" ", strip=True) or None
        return None

    def _parse_old_reddit_posts(
        self, html: str, fetch_limit: int, default_subreddit: str = ""
    ) -> list[dict]:
        records = []
        document = BeautifulSoup(html, "html.parser")
        for node in document.select(".thing.link[data-fullname]"):
            if len(records) >= fetch_limit:
                break
            native_id = node["data-fullname"].removeprefix("t3_")
            heading = node.select_one("a.title")
            if not heading or not native_id:
                continue
            group = node.get("data-subreddit") or default_subreddit
            thread = node.get("data-permalink") or f"/r/{group}/comments/{native_id}/"
            target = node.get("data-url")
            body = node.select_one(".expando .usertext-body .md")
            records.append({
                "id": native_id,
                "title": heading.get_text(" ", strip=True),
                "author": node.get("data-author") or "unknown",
                "subreddit": group,
                "permalink": thread,
                "url": target or urljoin(REDDIT_BASE, thread),
                "is_self": not target or "self" in node["class"],
                "selftext": body.get_text("\n", strip=True) if body else "",
                "created_utc": self._parse_old_reddit_timestamp(node),
                "num_comments": self._parse_comment_count(node),
                "link_flair_text": self._parse_flair(node),
                "score": self._parse_int(node.get("data-score")),
                "upvote_ratio": None,
            })
        return records

    @staticmethod
    def _parse_rss_date(entry: dict) -> datetime | None:
        for field in ("published", "updated"):
            parsed = entry.get(f"{field}_parsed")
            if parsed:
                try:
                    return datetime.fromtimestamp(calendar.timegm(parsed), tz=timezone.utc)
                except (ValueError, TypeError, OSError, OverflowError):
                    continue
        for field in ("published", "updated"):
            value = entry.get(field)
            if not value:
                continue
            try:
                stamp = parsedate_to_datetime(value)
            except (ValueError, TypeError, OverflowError):
                continue
            if stamp.tzinfo is None:
                stamp = stamp.replace(tzinfo=timezone.utc)
            return stamp.astimezone(timezone.utc)
        return None

    @staticmethod
    def _rss_post_id(entry_id: str, link: str) -> str | None:
        if re.fullmatch(r"t3_[A-Za-z0-9]+", entry_id):
            return entry_id[3:]
        try:
            parts = urlsplit(link)
        except ValueError:
            return None
        if parts.hostname not in {"reddit.com", "www.reddit.com", "old.reddit.com"}:
            return None
        match = re.match(r"/r/[^/]+/comments/([A-Za-z0-9]+)(?:/|$)", parts.path)
        return match[1] if match else None

    async def _fetch_subreddit_rss(
        self, cfg: RedditSubredditConfig, since: datetime
    ) -> list[ContentItem]:
        reply = await self._get_with_retry(
            f"{REDDIT_BASE}/r/{cfg.subreddit}/{cfg.sort}/.rss", _period(cfg), _FEED_HEADERS
        )
        _check_listing(reply)
        # A file-like input prevents feedparser from interpreting the body as a URL or path.
        feed = feedparser.parse(io.BytesIO(reply.content))
        if not validate_feed(feed):
            raise RedditBlockedError("invalid feed")

        posts = []
        for entry in feed.entries[:cfg.fetch_limit]:
            date = self._parse_rss_date(entry)
            link = entry.get("link") or entry.get("id")
            if not link or date is None or date < since:
                continue
            posts.append({
                "id": entry.get("id") or link,
                "title": feed_field(entry, "title"),
                "author": entry.get("author") or "unknown",
                "selftext": " ".join(feed_field(entry, "summary").split()),
                "subreddit": cfg.subreddit,
                "permalink": link,
                "created_utc": date.timestamp(),
                "num_comments": None,
                "is_self": None,
            })
        # Atom carries no voting data. It cannot support a score threshold.
        return await self._process_posts(
            posts, since, "subreddit-rss", f"r/{cfg.subreddit}", 0, cfg.category, cfg.profile
        )

    async def _process_posts(
        self,
        posts: list,
        since: datetime,
        subtype: str,
        source_name: str,
        min_score: int,
        category: str | None = None,
        profile: ProfileRoute = None,
    ) -> list[ContentItem]:
        accepted = []
        for post in posts:
            if not post.get("id") or (self._parse_int(post.get("score")) or 0) < min_score:
                continue
            try:
                item = self._parse_post(post, [], subtype, category, profile)
            except (ValueError, OverflowError, TypeError, OSError) as exc:
                logger.debug("Skipped malformed Reddit post in %s (%s)", source_name, type(exc).__name__)
                continue
            if item is None or item.published_at < since:
                continue
            key = post["id"]
            if subtype == "subreddit-rss":
                key = self._rss_post_id(key, post["permalink"])
            accepted.append((item, key))

        async def enrich(item: ContentItem, key: str | None) -> None:
            try:
                group = item.metadata["subreddit"]
                if group and key:
                    replies = await self._fetch_comments(group, key)
                else:
                    replies = await self._empty_comments()
                item.comments = self._build_comments(replies)
            except Exception as exc:
                logger.debug("Comments unavailable for %s (%s)", item.id, type(exc).__name__)

        if self.reddit_config.fetch_comments > 0:
            await asyncio.gather(*(enrich(item, key) for item, key in accepted))
        return [item for item, _ in accepted]

    def _parse_post(
        self,
        post: dict,
        comments: list[dict],
        subtype: str,
        category: str | None = None,
        profile: ProfileRoute = None,
    ) -> ContentItem | None:
        from_feed = subtype == "subreddit-rss"
        path = post.get("permalink") or ""
        discussion = path if from_feed else urljoin(REDDIT_BASE, path)
        text = post.get("selftext") or ""
        metadata = {
            "category": category,
            "score": post.get("score"),
            "num_comments": post.get("num_comments", 0),
            "upvote_ratio": post.get("upvote_ratio"),
            "discussion_url": discussion,
            "subreddit": post.get("subreddit", ""),
            "flair": post.get("link_flair_text"),
            "is_self": post.get("is_self", False),
        }
        if from_feed:
            metadata["fallback"] = "rss"
        else:
            text = _shorten(text, 1500)
        target = None if metadata["is_self"] else post.get("url")
        return ContentItem(
            id=self._generate_id(SourceType.REDDIT.value, subtype, post["id"]),
            source_type=SourceType.REDDIT,
            title=post.get("title") or "",
            url=_destination(discussion, target),
            author=post.get("author") or "unknown",
            content=text or None,
            published_at=datetime.fromtimestamp(post.get("created_utc", 0), tz=timezone.utc),
            metadata=metadata,
            comments=self._build_comments(comments),
            profile=profile,
        )

    @staticmethod
    async def _empty_comments() -> list[dict]:
        return []

    @staticmethod
    def _build_comments(comments: list[dict]) -> list[Comment]:
        return [
            Comment(
                source_type=SourceType.REDDIT,
                author=data.get("author") or "anon",
                score=data.get("score", 0),
                text=_shorten((data.get("body") or "").strip(), 500),
            )
            for data in comments
        ]

    async def _fetch_comments(self, subreddit: str, post_id: str) -> list[dict]:
        limit = self.reddit_config.fetch_comments
        if limit <= 0:
            return []
        async with self._comment_semaphore:
            html = await self._fetch_comments_html(subreddit, post_id, limit)
            if html:
                return html
            try:
                thread = await self._reddit_get(
                    f"{REDDIT_BASE}/r/{subreddit}/comments/{post_id}.json",
                    {"limit": limit, "depth": 1, "sort": "top", "raw_json": 1},
                )
            except (RedditBlockedError, httpx.HTTPError, ValueError):
                return []
            if not isinstance(thread, list) or len(thread) < 2:
                return []
            return _top(_children(thread[1], "t1"), limit)

    async def _fetch_comments_html(
        self, subreddit: str, post_id: str, fetch_limit: int
    ) -> list[dict]:
        try:
            page = await self._old_page(
                f"/r/{subreddit}/comments/{post_id}/", {"limit": fetch_limit, "sort": "top"}
            )
        except (RedditBlockedError, httpx.HTTPError):
            return []

        replies = []
        for node in BeautifulSoup(page, "html.parser").select(".comment[data-fullname]"):
            # Limit the moderator check to this comment's entry. A nested reply
            # may have a different author and moderator status.
            scope = node.find(class_="entry", recursive=False) or node
            badge = scope.select_one(".tagline .moderator")
            if badge and badge.find_parent(class_="comment") is node:
                continue
            text = scope.select_one(".usertext-body .md")
            if text and text.find_parent(class_="comment") is node:
                replies.append({
                    "body": text.get_text("\n", strip=True),
                    "author": node.get("data-author") or "anon",
                    "score": self._parse_int(node.get("data-score")) or 0,
                })
        return _top(replies, fetch_limit)
