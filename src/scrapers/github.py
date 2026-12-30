"""GitHub public activity, repository releases and trending charts."""

import os
import re
from collections.abc import AsyncIterator
from datetime import datetime, timezone
from urllib.parse import quote, urlencode

import httpx
from bs4 import BeautifulSoup, Tag

from ..common.datetime import ensure_utc
from ..models import ContentItem, GitHubSourceConfig, SourceType
from .base import BaseScraper, FetchResult

_WEB = "https://github.com"
_CHART_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}
_EVENTS = {"WatchEvent", "CreateEvent", "PushEvent", "PublicEvent", "ReleaseEvent"}


def _label(source: GitHubSourceConfig) -> str:
    if source.type == "trending":
        period, lang, spoken = source.trending_filters()
        parts = ["trending"]
        if period != "daily" or lang or spoken:
            parts.append(period)
        if lang:
            parts.append(f"lang={lang}")
        if spoken:
            parts.append(f"spoken={spoken}")
        return ":".join(parts)
    if source.type == "repo_releases" and source.owner and source.repo:
        return f"{source.owner}/{source.repo}"
    return source.username or source.type


def _text(row: Tag, selector: str) -> str:
    element = row.select_one(selector)
    return element.get_text(" ", strip=True) if element else ""


def _empty_chart(document: BeautifulSoup) -> bool:
    heading = _text(document, "main .blankslate-heading")
    normalized = " ".join(heading.casefold().replace("’", "'").split())
    return any(
        phrase in normalized
        for phrase in ("no trending repositories", "don't have any trending repositories")
    )


def _chart_details(row: Tag, repository: str, period: str) -> tuple[str, dict]:
    language = _text(row, '[itemprop="programmingLanguage"]')
    stars = _text(row, 'a[href$="/stargazers"]')
    change = _text(row, "span.d-inline-block.float-sm-right")
    digits = re.sub(r"\D", "", change)
    attributes = (
        ("Description", _text(row, "p")),
        ("Programming language", language),
        ("Total stars", stars),
    )
    summary = [f"GitHub trending repository ({period}): {repository}"]
    summary.extend(f"{label}: {value}" for label, value in attributes if value)
    if change:
        summary.append(change)
    return "\n".join(summary), {
        "language": language,
        "stars_total": stars,
        "stars_period": int(digits) if digits else None,
        "trending_period": period,
    }


def _activity(event: dict, repo: str) -> tuple[str, str | None, str]:
    url = f"{_WEB}/{repo}"
    match event["type"]:
        case "WatchEvent":
            return f"starred {repo}", "", url
        case "PublicEvent":
            return f"made {repo} public", "", url
        case "CreateEvent":
            creation = event["payload"]
            kind = creation.get("ref_type", "repository")
            return f"created {kind} in {repo}", creation.get("description", ""), url
        case "ReleaseEvent":
            release = event["payload"].get("release", {})
            title = f"released {release.get('tag_name', '')} in {repo}"
            return title, release.get("body", ""), release.get("html_url", url)
        case "PushEvent":
            push = event["payload"]
            commits = push.get("commits") or []
            if commits:
                messages = "\n".join(commit.get("message", "") for commit in commits[:3])
                return f"pushed {len(commits)} commit(s) to {repo}", messages, url
            branch = (push.get("ref") or "").removeprefix("refs/heads/")
            suffix = f" ({branch})" if branch else ""
            return f"pushed to {repo}{suffix}", "", url
        case _:
            raise ValueError("Unsupported GitHub event")


class GitHubScraper(BaseScraper):
    def __init__(self, sources: list[GitHubSourceConfig], http_client: httpx.AsyncClient):
        super().__init__({"sources": sources}, http_client)
        self.base_url = "https://api.github.com"
        self.token = os.getenv("GITHUB_TOKEN")

    def _get_headers(self) -> dict:
        headers = {"Accept": "application/vnd.github.v3+json", "User-Agent": "NewsRadar-Aggregator"}
        if self.token:
            headers["Authorization"] = f"token {self.token}"
        return headers

    async def fetch(self, since: datetime) -> FetchResult:
        result = FetchResult()
        for source in self.config["sources"]:
            if not source.enabled:
                continue
            name = _label(source)
            if source.type == "trending":
                await result.collect(name, self._fetch_trending(source, since))
            elif source.type == "repo_releases" and source.owner and source.repo:
                await result.collect(name, self._fetch_repo_releases(source, since))
            elif source.type == "user_events" and source.username:
                # An account contributes one success, even across several pages.
                # Commit each page immediately so later errors retain prior items.
                completed = False
                try:
                    async for batch in self._user_event_pages(source, since):
                        result.items.extend(batch)
                        completed = True
                except Exception as exc:
                    result.fail(name, exc)
                if completed:
                    result.successful += 1
            else:
                result.fail(name, ValueError("Invalid GitHub source configuration"))
        return result

    async def _fetch_trending(
        self, source: GitHubSourceConfig, since: datetime
    ) -> list[ContentItem]:
        period, language, spoken = source.trending_filters()
        path = f"/{quote(language, safe='')}" if language else ""
        query = {"since": period}
        if spoken:
            query["spoken_language_code"] = spoken
        response = await self.client.get(
            f"{_WEB}/trending{path}?{urlencode(query)}",
            headers=_CHART_HEADERS,
            follow_redirects=True,
        )
        response.raise_for_status()
        document = BeautifulSoup(response.text, "html.parser")
        rows = document.select("article.Box-row")
        # The chart is a snapshot. Date its entries by observation time and
        # preserve the positions of skipped rows when reporting ranks.
        captured = datetime.now(timezone.utc)
        items = []
        for rank, row in enumerate(rows, start=1):
            link = row.select_one("h2 a[href]")
            if link is None:
                continue
            repository = link["href"].strip("/")
            owner, _, project = repository.partition("/")
            if not owner or not project or "/" in project:
                continue
            text, metadata = _chart_details(row, repository, period)
            metadata.update(chart_rank=rank, chart_size=len(rows), category=source.category)
            items.append(ContentItem(
                id=self._generate_id("github", "trending", f"{captured.date()}:{repository}"),
                source_type=SourceType.GITHUB,
                title=repository,
                author=owner,
                content=text,
                url=f"{_WEB}/{repository}",
                published_at=captured,
                metadata=metadata,
                profile=source.profile,
            ))
        if not items and not _empty_chart(document):
            raise ValueError("Invalid GitHub Trending page")
        return items

    async def _user_event_pages(
        self, source: GitHubSourceConfig, since: datetime
    ) -> AsyncIterator[list[ContentItem]]:
        endpoint = f"{self.base_url}/users/{source.username}/events/public"
        seen = set()
        start = ensure_utc(since)
        for page in range(1, 4):
            response = await self.client.get(
                endpoint,
                headers=self._get_headers(),
                follow_redirects=True,
                params={"per_page": 100, "page": page},
            )
            response.raise_for_status()
            recent = [
                event for event in response.json()
                if ensure_utc(datetime.fromisoformat(event["created_at"])) >= start
            ]
            batch = []
            for event in recent:
                item = self._parse_event(event, source)
                if item and item.id not in seen:
                    batch.append(item)
                    seen.add(item.id)
            yield batch
            # Recent events of untracked types can precede tracked events.
            if not recent or "next" not in response.links:
                return

    def _parse_event(self, event: dict, source: GitHubSourceConfig) -> ContentItem | None:
        kind = event.get("type")
        if kind not in _EVENTS:
            return None
        repository = event["repo"]["name"]
        title, body, link = _activity(event, repository)
        return ContentItem(
            id=self._generate_id("github", "event", str(event["id"])),
            source_type=SourceType.GITHUB,
            title=f"{source.username} {title}",
            author=source.username,
            url=link,
            content=body,
            published_at=datetime.fromisoformat(event["created_at"]),
            metadata={"event_type": kind, "repo": repository, "category": source.category},
            profile=source.profile,
        )

    async def _fetch_repo_releases(
        self, source: GitHubSourceConfig, since: datetime
    ) -> list[ContentItem]:
        repository = f"{source.owner}/{source.repo}"
        response = await self.client.get(
            f"{self.base_url}/repos/{repository}/releases",
            headers=self._get_headers(),
            follow_redirects=True,
        )
        response.raise_for_status()
        start = ensure_utc(since)
        items = []
        for release in response.json():
            if release.get("draft") or not release.get("published_at"):
                continue
            published = datetime.fromisoformat(release["published_at"])
            if ensure_utc(published) < start:
                continue
            tag = release["tag_name"]
            items.append(ContentItem(
                id=self._generate_id("github", "release", str(release["id"])),
                source_type=SourceType.GITHUB,
                title=f"{repository} released {tag}",
                url=release["html_url"],
                author=release["author"]["login"],
                content=release.get("body", ""),
                published_at=published,
                metadata={
                    "repo": repository,
                    "tag": tag,
                    "prerelease": release.get("prerelease", False),
                    "category": source.category,
                },
                profile=source.profile,
            ))
        return items
