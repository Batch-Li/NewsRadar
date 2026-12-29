"""Attach a bounded sample of top-level comments to an identified discussion."""

import asyncio
import json
import re
import subprocess
import unicodedata
from urllib.parse import parse_qs, urlsplit

import httpx

from ..models import Comment, ContentItem, SourceType, TrendConfig
from .base import FetchResult


def _text(value: object) -> str:
    return " ".join(value.split()) if isinstance(value, str) else ""


def _count(value: object) -> int | None:
    return int(value) if re.fullmatch(r"[0-9]{1,20}", str(value)) else None


def _comments(rows: list, source: SourceType, limit: int) -> list[Comment]:
    comments = []
    seen = set()
    for row in rows:
        if not isinstance(row, dict) or any(row.get(key) for key in ("is_reply", "parent_id", "parent_cid")):
            continue
        text = _text(row.get("text") or row.get("content"))[:500]
        if not text or text in seen:
            continue
        seen.add(text)
        comments.append(Comment(
            text=text,
            author=_text(row.get("author") or row.get("user")) or None,
            score=_count(row.get("likes")),
            replies=_count(row.get("replies")),
            source_type=source,
        ))
        if len(comments) >= limit:
            break
    return comments


async def _bilibili_comments(client: httpx.AsyncClient, item: ContentItem, user_agent: str) -> list:
    aid = item.metadata.get("aid")
    if not aid or not _count(aid):
        return []  # A backup chart contains keywords, not videos.
    response = await client.get(
        "https://api.bilibili.com/x/v2/reply",
        params={"type": 1, "oid": aid, "sort": 2, "pn": 1, "ps": 20},
        headers={"User-Agent": user_agent, "Referer": "https://www.bilibili.com/"},
        timeout=8,
    )
    response.raise_for_status()
    payload = response.json()
    data = payload.get("data")
    if payload.get("code") != 0 or not isinstance(data, dict) or "replies" not in data:
        raise ValueError("Bilibili comments unavailable")
    rows = []
    for reply in data.get("replies") or []:
        if not isinstance(reply, dict) or reply.get("invisible") or reply.get("parent"):
            continue
        if str(reply.get("oid", aid)) != aid:
            continue
        content, member = reply.get("content"), reply.get("member")
        rows.append({
            "text": content.get("message") if isinstance(content, dict) else None,
            "author": member.get("uname") if isinstance(member, dict) else None,
            "likes": reply.get("like"),
            "replies": reply.get("rcount"),
        })
    return rows


def _opencli(site: str, command: str, target: str, *options: str) -> list[dict]:
    """Run only read adapters. Never include command arguments or raw output in errors."""
    if not target or target.startswith("-") or "\0" in target:
        return []
    process = subprocess.run(
        ["opencli", site, command, target, *options, "-f", "json"],
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        timeout=35, check=False,
    )
    if process.returncode:
        raise RuntimeError("OpenCLI read failed")
    data = json.loads(process.stdout)
    if isinstance(data, dict) and data.get("ok") is True:
        data = data.get("data")
    if not isinstance(data, list):
        raise ValueError("Unexpected OpenCLI response")
    return [row for row in data if isinstance(row, dict)]


def _normalized(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKC", text).casefold() if c.isalnum())


def _related_post(item: ContentItem) -> tuple[str, str] | None:
    """Require the topic in the returned title or caption before linking a post."""
    source = item.source_type
    topic = _normalized(item.title)
    if not topic:
        return None
    rows = _opencli(source.value, "search", item.title, "--limit", "3")
    for row in rows:
        title = _text(row.get("title") or row.get("desc"))
        if topic not in _normalized(title):
            continue
        url = _text(row.get("url"))
        if source == SourceType.WEIBO:
            post = str(row.get("id") or "")
            if not re.fullmatch(r"[A-Za-z0-9]+", post):
                continue
            if not _count(post):
                fields = _opencli("weibo", "post", post)
                post = next((str(f.get("value")) for f in fields if f.get("field") == "id"), "")
            if _count(post):
                return post, f"https://weibo.com/detail/{post}"
        elif source == SourceType.DOUYIN:
            video = re.fullmatch(r"https://www\.douyin\.com/video/([0-9]+)", url)
            if video:
                return video[1], url
        elif source == SourceType.XIAOHONGSHU:
            note = urlsplit(url)
            if (note.scheme == "https" and note.netloc == "www.xiaohongshu.com"
                    and re.fullmatch(r"/(?:explore|search_result)/[a-fA-F0-9]{24}", note.path)
                    and parse_qs(note.query).get("xsec_token")):
                # Only the local adapter receives the temporary signed URL.
                return url, "https://www.xiaohongshu.com/explore/" + note.path.split("/")[-1]
        elif source == SourceType.BILIBILI:
            bvid = _text(row.get("bvid"))
            if re.fullmatch(r"BV[0-9A-Za-z]+", bvid):
                return bvid, f"https://www.bilibili.com/video/{bvid}"
    return None


def _browser_comments(item: ContentItem, limit: int) -> tuple[list, str]:
    """Resolve a single post, video, note, or answer per chart entry."""
    source = item.source_type
    path = item.url.path or ""
    if source == SourceType.ZHIHU:
        question = re.fullmatch(r"/question/([0-9]+)", path)
        if not question:
            return [], ""
        answers = _opencli("zhihu", "question", question[1], "--limit", "1")
        if not answers or not _count(answers[0].get("id")):
            return [], ""
        answer = answers[0]["id"]
        target = f"answer:{question[1]}:{answer}"
        rows = _opencli("zhihu", "answer-comments", target, "--limit", str(limit), "--replies-limit", "0")
        return rows, f"https://www.zhihu.com/question/{question[1]}/answer/{answer}"

    video = re.fullmatch(r"/video/(BV[0-9A-Za-z]+)", path)
    if source == SourceType.BILIBILI and video:
        target, url = video[1], str(item.url)
    else:
        match = _related_post(item)
        if not match:
            return [], ""
        target, url = match
    return _opencli(source.value, "comments", target, "--limit", str(limit)), url


async def collect_trend_comments(
    result: FetchResult, settings: TrendConfig, client: httpx.AsyncClient, user_agent: str,
) -> None:
    """Bound requests per platform. A failed optional read never loses the chart."""
    for item in result.items[:settings.comment_item_limit]:
        try:
            if settings.comment_provider == "opencli":
                rows, url = await asyncio.to_thread(_browser_comments, item, settings.fetch_comments)
            elif item.source_type == SourceType.BILIBILI:
                rows = await _bilibili_comments(client, item, user_agent)
                url = str(item.url)
            else:
                raise ValueError("No public comment provider")
            comments = _comments(rows, item.source_type, settings.fetch_comments)
        except Exception as exc:
            # Exceptions can contain signed search URLs, session data, or adapter output.
            message = f"{settings.comment_provider} comment read failed ({type(exc).__name__})"
            result.fail("comments", RuntimeError(message))
            break
        if comments:
            item.comments = comments
            item.metadata.update(comment_count=len(comments), discussion_url=url)
