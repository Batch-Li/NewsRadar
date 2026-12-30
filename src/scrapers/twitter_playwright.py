"""Read profile timelines from normal X pages in isolated browser contexts."""

import asyncio
import json
import logging
import os
from contextlib import AsyncExitStack
from datetime import datetime
from html import escape, unescape
from pathlib import Path
from urllib.parse import quote

from ..common.datetime import ensure_utc, parse_timestamp
from ..models import ContentItem, SourceType, TwitterConfig
from .base import BaseScraper, FetchResult
from .social import post_timestamp, tweet_title

try:
    from playwright.async_api import async_playwright
except ImportError:
    async_playwright = None

PLAYWRIGHT_AVAILABLE = async_playwright is not None
# Compatibility hook for callers supplying a Playwright context manager.
# By default Chromium runs directly, without browser interception extensions.
Stealth = None
logger = logging.getLogger(__name__)


def _get_proxy() -> str:
    for name in ("PROXY", "https_proxy", "http_proxy", "all_proxy"):
        if value := os.getenv(name, "").strip():
            return value
    return ""


def _load_browser_cookies(file_path: str) -> list[dict]:
    """Translate an explicitly configured JSON export to Playwright's cookie format."""
    path = Path(file_path)
    if not path.is_file():
        return []
    records = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(records, list):
        raise ValueError("Expected an array of cookies")
    cookies = []
    for record in records:
        if not isinstance(record, dict):
            raise ValueError("Invalid cookie entry")
        name, value, domain = (record[k] for k in ("name", "value", "domain"))
        if not all(isinstance(v, str) for v in (name, value, domain)) or not name:
            raise ValueError("Invalid cookie fields")
        host = domain.lstrip(".").lower()
        if host not in ("x.com", "twitter.com") and not host.endswith((".x.com", ".twitter.com")):
            continue
        cookie = {
            "name": name, "value": value, "domain": domain,
            "path": record.get("path") or "/",
            "secure": record.get("secure", True),
            "httpOnly": record.get("httpOnly", False),
        }
        expiry = record.get("expirationDate")
        if isinstance(expiry, (float, int)) and expiry > 0:
            cookie["expires"] = expiry
        cookies.append(cookie)
    if records and not cookies:
        raise ValueError("No X cookies in export")
    return cookies


def _load_valid_cookie_sets(
    cookie_files: list[Path], result: FetchResult
) -> list[tuple[int, list[dict]]]:
    sessions = []
    for slot, path in enumerate(cookie_files):
        try:
            cookies = _load_browser_cookies(str(path))
        except (OSError, KeyError, ValueError, TypeError, RecursionError):
            # A parser exception can contain a line of JSON or a cookie value.
            result.fail(f"cookie_file_{slot + 1}", ValueError("Invalid cookie file"))
        else:
            sessions.append((slot, cookies))
    return sessions


def _mapping(value: object) -> dict:
    return value if isinstance(value, dict) else {}


def _field(value: dict, *path: str):
    for key in path:
        value = _mapping(value).get(key)
    return value


def _body(tweet: dict) -> str:
    note = _field(tweet, "note_tweet", "note_tweet_results", "result", "text")
    if isinstance(note, str) and note.strip():
        # Notes are plain text. Legacy content is already entity-encoded.
        return escape(note.strip(), quote=False)
    text = _field(tweet, "legacy", "full_text")
    return text if isinstance(text, str) else ""


def _full_text(tweet: dict) -> str:
    preview = _body(tweet)
    label, separator, _ = preview.partition(": ")
    if separator and label.startswith("RT @"):
        original = _field(tweet, "legacy", "retweeted_status_result", "result")
        if _field(original, "__typename") == "TweetWithVisibilityResults":
            original = original.get("tweet")
        if complete := _body(original):
            return label + separator + complete
    return preview


def _timeline_posts(node):
    """Walk the timeline containers, stopping at a post even if its body is empty."""
    if isinstance(node, list):
        for child in node:
            yield from _timeline_posts(child)
    elif isinstance(node, dict):
        legacy = _mapping(node.get("legacy"))
        if node.get("rest_id") and ("full_text" in legacy or "note_tweet" in node):
            yield node
            return
        for key, child in node.items():
            if key not in {"legacy", "quoted_status_result", "retweeted_status_result", "core"}:
                yield from _timeline_posts(child)


def _photos(legacy: dict) -> list[str]:
    media = _field(legacy, "extended_entities", "media") or _field(legacy, "entities", "media")
    if not isinstance(media, list):
        return []
    return [
        photo["media_url_https"] for photo in media
        if _field(photo, "type") == "photo" and _field(photo, "media_url_https")
    ]


class _Timeline:
    """Separate a confirmed empty response from a failed or missing response."""

    def __init__(self, since: datetime, limit: int):
        self.since = ensure_utc(since)
        self.limit = limit
        self.confirmed = False
        self.received_posts = False
        self.restricted = False
        self.rows: dict[str, dict] = {}

    async def receive(self, response) -> None:
        if "UserTweets" not in response.url:
            return
        if getattr(response, "status", 200) in (401, 403, 429):
            self.restricted = True
            return
        try:
            payload = _mapping(await response.json())
        except Exception:
            return
        errors = payload.get("errors")
        if errors:
            # A rejected request is not a transient rendering failure. Do not
            # submit it again through another session.
            if isinstance(errors, list) and any(
                _field(error, "code") in (32, 63, 88, 89, 179, 326) for error in errors
            ):
                self.restricted = True
            return
        profile = _mapping(_field(payload, "data", "user", "result"))
        if profile.get("__typename") == "UserUnavailable":
            return
        for container in (profile.get("timeline"), profile.get("timeline_v2"), payload):
            if not isinstance(container, dict):
                continue
            timeline = _mapping(container.get("timeline", container))
            if not any(isinstance(timeline.get(k), list) for k in ("entries", "instructions")):
                continue
            self.confirmed = True
            for tweet in _timeline_posts(timeline):
                self.received_posts = True
                if len(self.rows) >= self.limit:
                    return
                self._insert(tweet)
            return

    def _insert(self, tweet: dict) -> None:
        key = str(tweet["rest_id"])
        if key in self.rows:
            return
        legacy = _mapping(tweet.get("legacy"))
        raw = legacy.get("created_at")
        timestamp = post_timestamp(raw)
        text = _full_text(tweet)
        if not timestamp or timestamp < self.since or not text:
            return
        self.rows[key] = {
            "tweet_id": key, "text": text, "datetime_raw": raw,
            "datetime": raw if parse_timestamp(raw) else timestamp.isoformat(),
            "is_retweet": bool(legacy.get("retweeted_status_id_str")),
            "images": _photos(legacy),
        }


class TwitterPlaywrightScraper(BaseScraper):
    def __init__(self, config: TwitterConfig, http_client=None):
        super().__init__(config, http_client)

    async def fetch(self, since: datetime) -> FetchResult:
        result = FetchResult()
        if not self.config.enabled:
            return result
        if any(query.strip() for query in self.config.keywords):
            logger.warning("Keyword search requires Apify mode")
            result.fail("keywords", ValueError("Keyword search requires Apify mode"))
        users = [user for raw in self.config.users if (user := raw.strip().lstrip("@"))]
        if not users:
            return result
        if not PLAYWRIGHT_AVAILABLE:
            result.fail("playwright", ImportError("Install the twitter extra and Chromium to enable this source"))
            return result
        folder = Path(self.config.cookie_dir)
        pattern = self.config.cookie_file_pattern
        try:
            files = sorted(path for path in folder.glob(pattern) if path.is_file())
        except (ValueError, OSError, NotImplementedError):
            result.fail("cookies", ValueError("Invalid cookie directory or filename pattern"))
            return result
        if not files:
            result.fail("cookies", FileNotFoundError(f"No cookie files matching {pattern} in {folder}"))
            return result
        try:
            await self._fetch_users(since, users, files, result)
        except Exception as error:
            # Browser errors can include a proxy URL or serialized session state.
            message = str(error).splitlines()[0] if str(error) else type(error).__name__
            proxy = _get_proxy()
            if (proxy and proxy in message) or any(
                s in message.lower() for s in ("cookie", "token", "password", "://", "proxy", "authorization")
            ):
                message = "Chromium session failed"
            result.fail("browser", RuntimeError(message))
        return result

    async def _fetch_users(
        self, since: datetime, users: list[str], cookie_files: list[Path], result: FetchResult
    ) -> None:
        sessions = _load_valid_cookie_sets(cookie_files, result)
        if not sessions:
            return
        manager = async_playwright()
        if Stealth is not None:
            manager = Stealth().use_async(manager)
        async with manager as engine, AsyncExitStack() as resources:
            proxy = _get_proxy()
            browser = await engine.chromium.launch(
                headless=True, proxy={"server": proxy} if proxy else None
            )
            resources.push_async_callback(browser.close)
            contexts = []
            for slot, cookies in sessions:
                try:
                    context = await browser.new_context(
                        user_agent=(
                            "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                            f"(KHTML, like Gecko) Chrome/{130 + slot % 3}.0.0.0 Safari/537.36"
                        )
                    )
                    resources.push_async_callback(context.close)
                    await context.add_cookies(cookies)
                except Exception:
                    result.fail(f"cookie_file_{slot + 1}", ValueError("Invalid cookie file or session"))
                    continue
                contexts.append((slot, context))
                try:
                    warmup = await context.new_page()
                    try:
                        await warmup.goto("https://x.com/", wait_until="domcontentloaded", timeout=30000)
                    finally:
                        await warmup.close()
                    logger.info("Cookie #%d warm-up done", slot + 1)
                except Exception:
                    logger.warning("Cookie #%d warm-up unavailable", slot + 1)
            if not contexts:
                return

            async def collect(group, handles, *, retry=False):
                slot, ctx = group
                pending = []
                for user in handles:
                    logger.info("Reading @%s with cookie #%d", user, slot + 1)
                    try:
                        rows = await self._scrape_user(ctx, user, since)
                    except PermissionError:
                        result.fail(user, PermissionError("Timeline access unavailable"))
                        continue
                    except Exception:
                        rows = None
                    if rows is None:
                        if retry:
                            result.fail(user, RuntimeError("Could not fetch timeline after retrying"))
                        else:
                            pending.append(user)
                        continue
                    result.successful += 1
                    for row in rows:
                        if item := self._parse_tweet(row, user):
                            result.items.append(item)
                return pending

            # Only one page per account at a time. Retry transient loads after the first pass.
            count = len(contexts)
            pending = await asyncio.gather(*(
                collect(group, users[i::count]) for i, group in enumerate(contexts)
            ))
            await asyncio.gather(*(
                collect(contexts[(i + 1) % count], handles, retry=True)
                for i, handles in enumerate(pending) if handles
            ))

    async def _scrape_user(self, ctx, username: str, since: datetime) -> list[dict] | None:
        page = await ctx.new_page()
        feed = _Timeline(since, self.config.fetch_limit)
        try:
            page.on("response", feed.receive)
            await page.goto(
                f"https://x.com/{quote(username, safe='')}",
                wait_until="domcontentloaded", timeout=30000,
            )
            clock = asyncio.get_event_loop().time
            limit = clock() + 60
            bottom_count = 0
            await asyncio.sleep(1)
            while not feed.received_posts and not feed.restricted and clock() < limit:
                await page.mouse.move(400, 400)
                bottom = await page.evaluate(
                    """() => {
                        window.scrollBy(0, window.innerHeight);
                        return window.scrollY + window.innerHeight >= document.body.scrollHeight;
                    }"""
                )
                await asyncio.sleep(1.5)
                bottom_count = bottom_count + 1 if bottom else 0
                if bottom_count >= 3:
                    break
            if feed.restricted:
                raise PermissionError("Timeline access unavailable")
            return list(feed.rows.values()) if feed.confirmed else None
        finally:
            await page.close()

    def _parse_tweet(self, tweet: dict, username: str) -> ContentItem | None:
        if not isinstance(tweet, dict):
            return None
        timestamp = parse_timestamp(tweet.get("datetime"))
        key, text = tweet.get("tweet_id"), tweet.get("text")
        if not key or not timestamp or not isinstance(text, str) or not text:
            return None
        body = unescape(text)
        try:
            return ContentItem(
                source_type=SourceType.TWITTER,
                id=self._generate_id("twitter", "tweet", str(key)),
                title=tweet_title(username, body), content=body,
                url=f"https://x.com/{username}/status/{key}",
                author=username, published_at=timestamp, profile=self.config.profile,
                metadata={
                    "tweet_id": str(key), "category": self.config.category,
                    "images": tweet.get("images", []),
                    "is_retweet": tweet.get("is_retweet", False),
                },
            )
        except ValueError:
            return None
