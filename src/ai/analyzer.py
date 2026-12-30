"""Classify and score a batch of collected items."""

import asyncio
import logging

from pydantic import ValidationError
from rich.console import Console

from ..models import ContentAnalysis, ContentItem
from ..processing.content import render_comments, select_content
from ..processing.profiles import ProfileRegistry
from .classifier import ContentClassifier
from .client import AIClient
from .prompting.analysis import analysis_system_prompt, analysis_user_prompt
from .utils import parse_json_response, retry_ai_call, run_ai_batch


logger = logging.getLogger(__name__)
_COMMENT_LIMIT = 1500
_ENGAGEMENT = {
    "score": "score: {}",
    "descendants": "{} comments",
    "favorite_count": "{} likes",
    "retweet_count": "{} retweets",
    "reply_count": "{} replies",
    "view_count": "{} views",
    "upvote_ratio": "upvote ratio: {:.0%}",
}


def _discussion(item: ContentItem) -> str:
    lines = []
    comments = render_comments(item.comments, item.source_type)[:_COMMENT_LIMIT]
    if comments:
        lines.append(f"Community Comments:\n{comments}")
    metrics = [
        template.format(value)
        for key, template in _ENGAGEMENT.items()
        if (value := item.metadata.get(key))
    ]
    if metrics:
        lines.append("Engagement: " + ", ".join(metrics))
    return "\n".join(lines)


def _unscored(item: ContentItem, reason: str) -> ContentAnalysis:
    return ContentAnalysis(score=None, reason=reason, summary=item.title, tags=[])


class ContentAnalyzer:
    def __init__(
        self,
        ai_client: AIClient,
        profiles: ProfileRegistry,
        console: Console | None = None,
        *,
        concurrency: int = 1,
        throttle_sec: float = 0.0,
    ):
        self.client = ai_client
        self.profiles = profiles
        self.console = console or Console()
        self.classifier = ContentClassifier(ai_client, profiles)
        self.concurrency = max(1, concurrency)
        self.throttle_sec = max(0.0, throttle_sec)

    @staticmethod
    def _parse_json_response(response: str) -> dict | None:
        return parse_json_response(response)

    async def analyze_batch(self, items: list[ContentItem]) -> list[ContentItem]:
        errors = await run_ai_batch(
            items, self._analyze_item,
            concurrency=self.concurrency,
            console=self.console,
            label="Analyzing items",
            throttle=self.throttle_sec,
        )
        for item, failure in zip(items, errors):
            if failure is not None:
                logger.error("Analysis of %s failed (%s)", item.id, failure)
                if item.processing is not None:
                    item.processing.analysis = _unscored(item, "Analysis failed")
                    item.processing.artifacts.clear()
        return list(items)

    @retry_ai_call
    async def _analyze_item(self, item: ContentItem) -> None:
        profile = await self.classifier.resolve(item)
        state = item.processing
        if state is None:
            raise AssertionError("A resolved profile requires item.processing")
        state.artifacts.clear()
        policy = profile.definition.content
        body = select_content((item.content or "").strip(), policy.analysis_max_chars, policy.sampling)
        system = analysis_system_prompt(profile)
        user = analysis_user_prompt(
            item,
            f"Content: {body}" if body else "",
            _discussion(item),
        )
        result = await self.client.complete(system=system, user=user)
        analysis, problem = self._validate_analysis_response(result)
        if analysis is None:
            repair = (
                f"{user}\n\nThe response failed validation ({problem}). "
                "Reassess the item and output one corrected JSON object."
            )
            result = await self.client.complete(system=system, user=repair, temperature=0)
            analysis, problem = self._validate_analysis_response(result)
        if analysis is None:
            logger.warning("Cannot score %s (%s)", item.id, problem)
            analysis = _unscored(item, "Analysis response parse failed")
        state.analysis = analysis

    @classmethod
    def _validate_analysis_response(cls, response: str) -> tuple[ContentAnalysis | None, str]:
        payload = cls._parse_json_response(response)
        if payload is None:
            return None, "response was not a JSON object"
        try:
            analysis = ContentAnalysis.model_validate(payload)
        except ValidationError as exc:
            issue = exc.errors(include_input=False, include_url=False)[0]
            path = ".".join(map(str, issue["loc"]))
            return None, f"invalid field {path}: {issue['type']}"
        if analysis.score is None:
            return None, "score is required by the analysis contract"
        return analysis, ""
