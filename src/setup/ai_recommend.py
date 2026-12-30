"""Find optional additions to an existing set of subscription suggestions."""

import asyncio
import logging

from ..ai.client import create_ai_client
from ..ai.utils import parse_json_response
from ..models import AIConfig
from .prompts import RECOMMEND_SYSTEM, RECOMMEND_USER

_SUPPORTED_SOURCE_TYPES = {
    "github_repo", "github_trending", "github_user", "reddit_subreddit", "rss", "telegram",
}


def _recommendable(entry: object) -> bool:
    if not isinstance(entry, dict):
        return False
    kind = entry.get("type")
    return (
        isinstance(kind, str)
        and kind in _SUPPORTED_SOURCE_TYPES
        and isinstance(entry.get("config"), dict)
        and isinstance(entry.get("description", ""), str)
    )


async def get_ai_recommendations(
    ai_config: AIConfig, interests: str, existing_sources: list[dict]
) -> list[dict]:
    # A private feed URL can contain credentials. Only share the catalog labels.
    labels = [
        f"- {source.get('type', '')} — {source.get('description', '')}"
        for source in existing_sources
    ]
    request = RECOMMEND_USER.format(
        interests=interests, existing_sources="\n".join(labels) or "(none)"
    )
    try:
        client = create_ai_client(ai_config)
        reply = await client.complete(system=RECOMMEND_SYSTEM, user=request)
        parsed = parse_json_response(reply)
    except Exception as error:
        # Optional discovery must not block configuration. A provider error may
        # contain request data, so expose only the failure class in diagnostics.
        logging.getLogger(__name__).debug("Discovery failed (%s)", type(error).__name__)
        return []

    rows = parsed.get("sources") if isinstance(parsed, dict) else None
    if not isinstance(rows, list):
        return []
    return [dict(row, origin="ai") for row in rows if _recommendable(row)]


def get_ai_recommendations_sync(
    ai_config: AIConfig, interests: str, existing_sources: list[dict]
) -> list[dict]:
    return asyncio.run(get_ai_recommendations(ai_config, interests, existing_sources))
