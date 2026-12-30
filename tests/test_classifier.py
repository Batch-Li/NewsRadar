"""Classification choices, persisted state, and the text shown to the model."""

import asyncio
import json
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import AsyncMock

import pytest

from src.ai.classifier import ContentClassifier
from src.ai.errors import AIProviderUnavailableError
from src.ai.prompting.common import UNTRUSTED_INPUT_RULE
from src.models import (
    ClassificationResult,
    Comment,
    ContentAnalysis,
    ContentArtifact,
    ContentItem,
    ProcessingResult,
    SourceType,
)
from src.processing.profiles import ProfileRegistry


@pytest.fixture(scope="module")
def catalog():
    return ProfileRegistry.load(Path("profiles"), "tech-news")


@pytest.fixture
def article():
    return ContentItem(
        id="atlas", title="New maps", url="https://atlas.example/",
        source_type="hackernews", content="  Polar projection   ",
        published_at=datetime(2025, 10, 1, tzinfo=timezone.utc),
    )


@pytest.fixture
def router(catalog):
    ai = AsyncMock()
    ai.complete.return_value = json.dumps(
        {"profile": "tech-blog", "confidence": 0.84, "reason": "Tutorial"}
    )
    return ContentClassifier(ai, catalog), ai.complete


@pytest.mark.parametrize("requested", ["science-news", "tech-blog", None])
def test_refresh_keeps_only_compatible_work(article, router, requested):
    classifier, send = router
    previous = ProcessingResult(
        classification=ClassificationResult(
            profile="tech-blog", method="ai_match", confidence=0.95, reason="Case study"
        ),
        analysis=ContentAnalysis(score=7, summary="Map", reason="Methods"),
        artifacts={"en": ContentArtifact(language="en", title="Contours")},
    )
    article.processing = previous.model_copy(deep=True)
    article.profile = requested
    selected = asyncio.run(classifier.resolve(article))
    send.assert_not_awaited()
    if requested == "science-news":
        assert selected.id == article.processing.classification.profile == requested
        assert article.processing.classification.method == "source_override"
        assert article.processing.analysis is None
        assert not article.processing.artifacts
    else:
        assert selected.id == "tech-blog"
        assert article.processing == previous


def test_routing_catalog_and_cached_choice(article, router, catalog):
    classifier, send = router
    allowed = ["science-news", "tech-blog"]
    article.profile = allowed
    for _ in range(2):
        assert asyncio.run(classifier.resolve(article)).id == "tech-blog"
    send.assert_awaited_once()
    request = send.await_args.kwargs
    assert UNTRUSTED_INPUT_RULE in request["system"]
    for profile in catalog.profiles:
        assert (profile.match_prompt in request["user"]) == (profile.id in allowed)
    assert article.profile == allowed
    assert article.processing.classification == ClassificationResult(
        method="ai_match", profile="tech-blog", confidence=0.84, reason="Tutorial"
    )


@pytest.mark.parametrize("invalid", [[], ["tech-blog", "tech-blog"], ["tech-blog", "unlisted"]])
def test_broken_restriction_prevents_model_access(article, router, invalid):
    classifier, send = router
    article.profile = invalid
    with pytest.raises(ValueError):
        asyncio.run(classifier.resolve(article))
    assert article.processing is None
    send.assert_not_awaited()


@pytest.mark.parametrize(
    "options, expected",
    [
        (["science-news", "finance-news"], "science-news"),
        (["finance-news", "tech-news"], "tech-news"),
    ],
)
def test_recover_inside_the_catalog_when_answer_is_outside(article, router, options, expected):
    classifier, send = router
    article.profile = options
    assert asyncio.run(classifier.resolve(article)).id == expected
    choice = article.processing.classification
    assert choice.confidence == 0
    assert choice.profile in options
    assert choice.reason
    send.assert_awaited_once()


def test_no_silent_fallback_for_unavailable_provider(article, router):
    classifier, send = router
    send.side_effect = AIProviderUnavailableError("offline")
    with pytest.raises(AIProviderUnavailableError):
        asyncio.run(classifier.resolve(article))


@pytest.mark.parametrize(
    "source, rendered",
    [("hackernews", "[Ray]: Polar ice"), ("twitter", "[@Ray | ❤️ 12 | 💬 2] Polar ice")],
)
def test_excerpt_renders_discussion_for_its_source(article, router, source, rendered):
    classifier, send = router
    article.source_type = SourceType(source)
    article.comments = [
        Comment(source_type=source, author="Ray", text="Polar ice", score=12, replies=2)
    ]
    asyncio.run(classifier.resolve(article))
    prompt = send.await_args.kwargs["user"]
    assert f"Polar projection\n\n--- Top Comments ---\n\n{rendered}" in prompt


@pytest.mark.parametrize(
    "body",
    ["Coordinates", "North\n\n--- Top Comments ---\n\nSouth", "ø" * 2007],
)
def test_excerpt_strips_before_truncating_and_preserves_body_markers(article, router, body):
    classifier, send = router
    article.content = f" \n  {body}\n "
    asyncio.run(classifier.resolve(article))
    prompt = send.await_args.kwargs["user"]
    assert body[:2000] in prompt
    assert article.content not in prompt
    assert "ø" * 2001 not in prompt
    assert prompt.count("--- Top Comments ---") == body.count("--- Top Comments ---")
