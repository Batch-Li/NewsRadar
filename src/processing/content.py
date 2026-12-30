"""Render a story and its discussion for the analysis and enrichment stages."""

from collections.abc import Iterable
from itertools import groupby
from typing import Literal

from ..models import Comment, SourceType


def comment_identity(comment: Comment) -> tuple[SourceType | None, str | None, str]:
    """Votes and reply counts can change between two reads of a discussion."""
    return comment.source_type, comment.author, comment.text


def _format_comment(comment: Comment) -> str:
    if comment.source_type == SourceType.TWITTER:
        handle = (comment.author or "unknown").lstrip("@")
        stats = f"❤️ {comment.score or 0} | 💬 {comment.replies or 0}"
        return f"[@{handle} | {stats}] {comment.text}"

    label = comment.author or "anon"
    if comment.source_type == SourceType.REDDIT:
        label += f" ({comment.score or 0} pts)"
    return f"[{label}]: {comment.text}"


def render_comments(
    comments: Iterable[Comment], primary_source_type: SourceType | None = None
) -> str:
    sections: list[str] = []
    last_named = primary_source_type
    for source, replies in groupby(comments, key=lambda reply: reply.source_type):
        spacing = "\n" if source == SourceType.TWITTER else "\n\n"
        section = spacing.join(map(_format_comment, replies))
        if source is not None:
            if last_named is not None and last_named != source:
                section = f"--- From {source.value} ---\n{section}"
            last_named = source
        sections.append(section)
    return "\n\n".join(sections)


def render_visible_content(
    content: str | None,
    comments: Iterable[Comment],
    primary_source_type: SourceType | None = None,
) -> str:
    body = (content or "").strip()
    discussion = render_comments(comments, primary_source_type)
    if not discussion:
        return body
    parts = [body, "--- Top Comments ---", discussion]
    return "\n\n".join(part for part in parts if part)


_EXCERPTS = (
    "[Opening excerpt]\n",
    "\n\n[Middle excerpt]\n",
    "\n\n[Closing excerpt]\n",
)
_HEADER_COST = sum(map(len, _EXCERPTS))


def select_content(
    content: str, max_chars: int, sampling: Literal["prefix", "head-middle-tail"]
) -> str:
    text = content.strip()
    available = max_chars - _HEADER_COST
    if sampling == "prefix" or len(text) <= max_chars or available < 4:
        return text[:max(0, max_chars)]

    # Allocate the rounding remainder to the conclusion. Clamp the center
    # window to the gap, even when the source barely exceeds the budget.
    opening = available * 4 // 10
    middle = available * 3 // 10
    closing_start = len(text) - (available - opening - middle)
    center = len(text) // 2 - middle // 2
    start = min(closing_start - middle, max(opening, center))
    selections = (text[:opening], text[start:start + middle], text[closing_start:])
    return "".join(label + piece for label, piece in zip(_EXCERPTS, selections))
