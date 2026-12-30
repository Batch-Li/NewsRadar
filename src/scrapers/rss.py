"""Read configured RSS and Atom sources while preserving per-source results."""

import asyncio
import calendar
import hashlib
import io
import logging
import os
import re
from collections import defaultdict
from collections.abc import Iterator, Mapping
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import urljoin, urlsplit, urlunsplit

import feedparser
import httpx

from .. import __version__
from ..common.html import feed_field, feed_text
from ..common.retry import retry_after_seconds
from ..extractors import ExtractorRegistry
from ..models import ContentItem, RSSSourceConfig, SourceType
from .base import URL_IS_FALLBACK_KEY, BaseScraper, FetchResult
from .feed import validate_feed

logger = logging.getLogger(__name__)
RSS_USER_AGENT = f"NewsRadar/{__version__}"
MAX_CONCURRENT_FEEDS = 3
RATE_LIMIT_RETRIES = 3
RATE_LIMIT_BACKOFF_SEC = 15.0
RATE_LIMIT_MAX_WAIT_SEC = 60.0

_URL_IN_TEXT_RE = re.compile(r"""https?://[^\s'"<>]+""", re.IGNORECASE)
_VARIABLE = re.compile(r"\$\{([A-Za-z_][A-Za-z_0-9]*)\}")


def _expand_feed_url(source: RSSSourceConfig) -> str:
    return _VARIABLE.sub(
        lambda match: os.environ.get(match[1], match[0]), str(source.url)
    )


def _sanitize_feed_url(url: str) -> str:
    parts = urlsplit(url)
    host = parts.hostname or ""
    if ":" in host:
        host = f"[{host}]"
    if parts.port is not None:
        host += f":{parts.port}"
    return urlunsplit((parts.scheme, host, parts.path, "", ""))


def _feed_id(raw_url: str, safe_url: str) -> str:
    """The configured query distinguishes feeds without exposing it in storage."""
    address = urlsplit(safe_url)
    name = (address.netloc + address.path).replace("/", "_")
    query = urlsplit(raw_url).query
    if query:
        name += "_q" + hashlib.sha256(query.encode()).hexdigest()[:8]
    return name


def _redact_feed_error(exc: Exception, raw_urls: list[str], safe_url: str) -> str:
    def redact(match: re.Match[str]) -> str:
        try:
            return _sanitize_feed_url(match[0])
        except ValueError:
            return safe_url

    message = str(exc)
    for raw in sorted(raw_urls, key=len, reverse=True):
        if raw:
            message = message.replace(raw, safe_url)
    return f"{type(exc).__name__}: {_URL_IN_TEXT_RE.sub(redact, message)}"


def _parse_document(
    response: httpx.Response, location: str | None = None
) -> feedparser.FeedParserDict:
    # A string would let feedparser open a path or URL supplied by the publisher.
    headers = {key.lower(): value for key, value in response.headers.items()}
    if location:
        headers["content-location"] = location
    return feedparser.parse(io.BytesIO(response.content), response_headers=headers)


def _link_entries(response: httpx.Response, base_url: str, entries: list) -> list:
    """Resolve nested XML bases without changing the identifiers in the first parse."""
    location = response.headers.get("content-location")
    if not location and b"xml:base" not in response.content:
        return entries
    if not entries:
        return entries
    document = _sanitize_feed_url(urljoin(base_url, location or ""))
    resolved = _parse_document(response, document).entries
    return resolved if len(resolved) == len(entries) else entries


def _alternatives(entry: dict) -> Iterator[str]:
    bodies = entry.get("content")
    if isinstance(bodies, (tuple, list)):
        for body in bodies:
            if not isinstance(body, Mapping):
                continue
            media = body.get("type", "")
            if not isinstance(media, str):
                continue
            mime = media.partition(";")[0].strip().lower()
            if mime.startswith("text/") or mime in {"", "html", "xhtml", "application/xhtml+xml"}:
                yield feed_text(body.get("value"), media)

    yield feed_field(entry, "summary")
    yield feed_field(entry, "description")


async def _download(client: httpx.AsyncClient, url: str) -> httpx.Response:
    headers = {"User-Agent": RSS_USER_AGENT}
    for attempt in range(RATE_LIMIT_RETRIES + 1):
        response = await client.get(url, headers=headers, follow_redirects=True)
        if response.status_code != 429 or attempt == RATE_LIMIT_RETRIES:
            break
        delay = retry_after_seconds(
            response.headers.get("Retry-After"),
            default=RATE_LIMIT_BACKOFF_SEC * (attempt + 1),
        )
        if delay > RATE_LIMIT_MAX_WAIT_SEC:
            break
        await asyncio.sleep(delay)
    response.raise_for_status()
    return response


class RSSScraper(BaseScraper):
    def __init__(
        self,
        sources: list[RSSSourceConfig],
        http_client: httpx.AsyncClient,
        extractors: ExtractorRegistry | None = None,
    ):
        super().__init__({"sources": sources}, http_client)
        self._extractors = extractors

    async def fetch(self, since: datetime) -> FetchResult:
        slots = asyncio.Semaphore(MAX_CONCURRENT_FEEDS)
        by_host = defaultdict(asyncio.Lock)

        async def run(source: RSSSourceConfig) -> FetchResult:
            # Wait for the publisher before reserving one of the shared slots.
            async with by_host[source.url.host], slots:
                try:
                    return await self._fetch_feed(source, since)
                except Exception as exc:
                    raw = str(source.url)
                    message = _redact_feed_error(
                        exc, [raw, _expand_feed_url(source)], _sanitize_feed_url(raw)
                    )
                    return FetchResult(failures={source.name: message})

        async with asyncio.TaskGroup() as group:
            tasks = [
                group.create_task(run(source))
                for source in self.config["sources"]
                if source.enabled
            ]

        result = FetchResult()
        for task in tasks:
            part = task.result()
            result.items.extend(part.items)
            result.failures.update(part.failures)
            result.successful += part.successful
        return result

    async def _fetch_feed(self, source: RSSSourceConfig, since: datetime) -> FetchResult:
        configured = str(source.url)
        fallback = _sanitize_feed_url(configured)
        request_url = _expand_feed_url(source)
        response = await _download(self.client, request_url)
        feed = _parse_document(response)
        if not validate_feed(feed, allow_mislabeled=True):
            raise ValueError("Invalid RSS/Atom feed")

        # Redirects affect navigation, while history and missing links use the source.
        base = fallback
        if response.history and isinstance(response.url, (str, httpx.URL)):
            base = _sanitize_feed_url(str(response.url))
        links = _link_entries(response, base, feed.entries)
        namespace = _feed_id(configured, fallback)
        extractor = None
        if self._extractors and source.content_extractor:
            extractor = self._extractors.get(source.content_extractor)

        result = FetchResult()
        for position, entry in enumerate(feed.entries, start=1):
            try:
                published = self._parse_date(entry)
                if published is None or published < since:
                    continue
                reference = (links[position - 1].get("link") or "").strip()
                article = urljoin(base, reference) if reference else None
                item = self._item(source, namespace, entry, published, article, fallback)
                if article and extractor:
                    full_text = await extractor.extract(article, self.client)
                    if full_text and full_text.strip():
                        item.content = full_text
                result.items.append(item)
            except Exception as exc:
                target = f"{source.name}/entry:{position}"
                error = _redact_feed_error(exc, [request_url, configured], fallback)
                result.failures[target] = error.splitlines()[0]
                logger.warning("Skipping RSS entry %s (%s)", target, result.failures[target])

        result.successful = int(bool(result.items) or not result.failures)
        return result

    def _item(
        self,
        source: RSSSourceConfig,
        namespace: str,
        entry: dict,
        published: datetime,
        article: str | None,
        fallback: str,
    ) -> ContentItem:
        title = feed_field(entry, "title")
        identity = entry.get("id") or entry.get("link") or f"{title}\n{published.isoformat()}"
        digest = hashlib.sha256(identity.encode()).hexdigest()[:16]
        metadata = {
            "feed_name": source.name,
            "category": source.category,
            "tags": [tag.term for tag in entry.get("tags", [])],
        }
        if not article:
            metadata[URL_IS_FALLBACK_KEY] = True
        return ContentItem(
            id=self._generate_id("rss", namespace, digest),
            source_type=SourceType.RSS,
            title=title or "Untitled",
            url=article or fallback,
            content=self._extract_content(entry),
            author=entry.get("author") or source.name,
            published_at=published,
            fetched_at=datetime.now(timezone.utc),
            metadata=metadata,
            profile=source.profile,
        )

    def _parse_date(self, entry: dict) -> datetime | None:
        for key in ("published", "updated", "created"):
            if key not in entry:
                continue
            try:
                parts = entry.get(f"{key}_parsed")
                if parts:
                    return datetime.fromtimestamp(calendar.timegm(parts), timezone.utc)
                value = parsedate_to_datetime(entry[key])
                return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
            except (ValueError, IndexError, TypeError, OverflowError, OSError):
                continue
        return None

    def _extract_content(self, entry: dict) -> str:
        candidates = (text for text in _alternatives(entry) if text.strip())
        return max(candidates, key=len, default="")
