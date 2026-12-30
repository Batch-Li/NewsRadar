"""Read the Hacker News front page and its first-level discussions."""

import asyncio
from datetime import datetime, timezone
from html import unescape

import httpx

from ..common.html import html_to_text
from ..models import Comment, ContentItem, HackerNewsConfig, SourceType
from .base import BaseScraper, FetchResult

TOP_COMMENTS_LIMIT = 5


def _visible(record: dict) -> bool:
    return not (record.get("dead") or record.get("deleted"))


def _comment(record: dict) -> Comment:
    body = html_to_text(record.get("text") or "")
    return Comment(
        source_type=SourceType.HACKERNEWS,
        author=record.get("by") or "anon",
        text=body if len(body) <= 500 else body[:497] + "...",
    )


class HackerNewsScraper(BaseScraper):
    def __init__(self, config: HackerNewsConfig, http_client: httpx.AsyncClient):
        super().__init__(config.model_dump(), http_client)
        self.base_url = "https://hacker-news.firebaseio.com/v0"

    async def _read(self, resource: str):
        response = await self.client.get(f"{self.base_url}/{resource}.json")
        response.raise_for_status()
        return response.json()

    async def fetch(self, since: datetime) -> FetchResult:
        report = FetchResult()
        if not self.config["enabled"]:
            return report

        try:
            chart = await self._read("topstories")
            if not isinstance(chart, list):
                raise ValueError("Hacker News returned an invalid story list")
        except Exception as exc:
            report.fail("topstories", exc)
            return report

        # Positions refer to the full chart, including stories outside our time window.
        ids = chart[: max(0, self.config["fetch_top_stories"])]
        batches = await asyncio.gather(
            *(self._fetch_story_item(key, since) for key in ids),
            return_exceptions=True,
        )
        for position, (key, batch) in enumerate(zip(ids, batches), start=1):
            if isinstance(batch, Exception):
                report.fail(f"story:{key}", batch)
                continue
            if isinstance(batch, BaseException):
                raise batch

            report.successful += 1
            for story in batch:
                story.metadata.update(chart_rank=position, chart_size=len(chart))
                report.items.append(story)
        return report

    async def _fetch_story(self, story_id: int) -> dict | None:
        return await self._read(f"item/{story_id}")

    async def _fetch_story_item(self, story_id: int, since: datetime) -> list[ContentItem]:
        story = await self._fetch_story(story_id)
        if not story or not _visible(story) or story.get("type", "story") != "story":
            return []
        published = datetime.fromtimestamp(story["time"], tz=timezone.utc)
        if published < since or story.get("score", 0) < self.config["min_score"]:
            return []

        children = (story.get("kids") or [])[:TOP_COMMENTS_LIMIT]
        return [self._parse_story(story, await self._fetch_comments(children))]

    async def _fetch_comments(self, comment_ids: list[int]) -> list[dict]:
        replies = await asyncio.gather(
            *(self._fetch_story(key) for key in comment_ids),
            return_exceptions=True,
        )
        live = []
        for reply in replies:
            if isinstance(reply, asyncio.CancelledError):
                raise reply
            if isinstance(reply, dict) and _visible(reply) and reply.get("text"):
                live.append(reply)
        return live

    def _parse_story(self, story: dict, comments: list[dict]) -> ContentItem:
        key = str(story["id"])
        discussion = f"https://news.ycombinator.com/item?id={key}"
        return ContentItem(
            id=self._generate_id(SourceType.HACKERNEWS.value, "story", key),
            source_type=SourceType.HACKERNEWS,
            title=unescape(story.get("title") or ""),
            url=story.get("url") or discussion,
            author=story.get("by") or "unknown",
            content=html_to_text(story.get("text") or "") or None,
            published_at=datetime.fromtimestamp(story["time"], tz=timezone.utc),
            comments=[_comment(row) for row in comments],
            profile=self.config.get("profile"),
            metadata={
                "discussion_url": discussion,
                "type": story.get("type", "story"),
                "category": self.config.get("category"),
                "descendants": story.get("descendants", 0),
                "score": story.get("score", 0),
                "comment_count": len(comments),
            },
        )
