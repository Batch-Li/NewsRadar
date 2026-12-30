"""Limits and evidence boundaries in the enrichment prompts."""

from datetime import datetime, timezone
from pathlib import Path

import pytest

from src.ai.prompting import enrichment
from src.ai.prompting.common import EVIDENCE_RULES, UNTRUSTED_INPUT_RULE
from src.models import Comment, ContentItem
from src.processing.profiles import ProfileRegistry


@pytest.fixture(scope="module")
def profiles():
    return ProfileRegistry.load(Path("profiles"), "tech-news")


@pytest.fixture
def story():
    return ContentItem(
        id="board", source_type="hackernews", title="Survey update",
        url="https://example.org/source", published_at=datetime(2026, 1, 3, tzinfo=timezone.utc),
        content="Marker\n\n--- Top Comments ---\n\nSurvey ends here.",
        comments=[Comment(text="Have another look", author="Mira", source_type="hackernews")],
    )


def test_separate_tool_scope_from_editorial_instructions(profiles):
    news = profiles.get("tech-news")
    plan = enrichment.tool_planning_prompt(news.definition.enrichment.blocks)
    draft = enrichment.artifact_prompt(news)
    assert news.enrichment_prompt not in plan
    assert news.analysis_prompt not in plan
    assert news.enrichment_prompt in draft
    assert UNTRUSTED_INPUT_RULE in draft and EVIDENCE_RULES in draft
    for block in news.definition.enrichment.blocks:
        assert block.id in plan
        assert all(tool in plan for tool in block.tools)
    assert "tool_requests" in plan
    assert "source_refs" in draft


@pytest.mark.parametrize("code, name", [("ru", "Russian"), ("ar", "Arabic")])
def test_target_is_named_in_addition_to_the_language_tag(code, name):
    prompt = enrichment.artifact_language_suffix(code)
    assert name in prompt and code in prompt


@pytest.mark.parametrize("profile_id", ["tech-blog", "tech-news"])
def test_profile_selects_sampling_and_character_budget(profiles, story, profile_id):
    profile = profiles.get(profile_id)
    limit = profile.definition.content.enrichment_max_chars
    story.content = "Opening" + "ø" * limit + "Meridian" + "ø" * limit + "Closing"
    text = enrichment.item_context(story, profile, include_content=True)
    assert "Opening" in text
    assert limit - 250 < text.count("ø") < limit
    for marker in ("Meridian", "Closing"):
        assert (marker in text) == (profile_id == "tech-blog")


@pytest.mark.parametrize("include", [True, False])
def test_source_and_discussion_can_be_withheld_together(profiles, story, include):
    text = enrichment.item_context(story, profiles.get("tech-news"), include_content=include)
    assert story.title in text
    if include:
        body, comments = text.split("# Community comments")
        assert story.content in body
        assert "Mira" not in body
        assert "[Mira]: Have another look" in comments
    else:
        assert all(token not in text for token in ("Marker", "Survey ends", "Mira", "Have another"))


def test_discussion_budget_includes_speaker(profiles, story):
    story.comments[0].text = "※" * 2100
    text = enrichment.item_context(story, profiles.get("tech-news"), include_content=True)
    assert "[Mira]: " + "※" * (2000 - len("[Mira]: ")) in text
    assert text.count("※") + len("[Mira]: ") == 2000
