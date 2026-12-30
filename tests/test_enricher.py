"""Exercise planning, permission checks, and artifact validation as a single flow."""

import asyncio
import json
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import AsyncMock

import pytest
from rich.console import Console

from src.ai.enricher import ContentEnricher
from src.models import (
    ClassificationResult,
    ContentAnalysis,
    ContentArtifact,
    ContentItem,
    ProcessingResult,
)
from src.processing.profiles import ProfileRegistry
from src.processing.tools import ToolRegistry, ToolResult


def article(key="map", profile="tech-news"):
    return ContentItem(
        id=key, source_type="rss", profile=profile,
        title="North polar atlas", url=f"https://atlas.example/{key}",
        published_at=datetime(2026, 6, 3, tzinfo=timezone.utc),
        processing=ProcessingResult(
            classification=ClassificationResult(profile=profile, method="source_override"),
            analysis=ContentAnalysis(reason="Field study", score=8, summary="Revised contours"),
        ),
    )


def lookup(block="background", tool="web_search", **arguments):
    return dict(block_id=block, tool=tool, purpose="Verify the survey dates", arguments=arguments)


def plan(*requests):
    return {"tool_requests": list(requests)}


def draft(*keys, **references):
    return {
        "title": "New observations",
        "blocks": [
            {"id": key, "title": key.title(), "content": "New map", "source_refs": references.get(key, [])}
            for key in keys
        ],
    }


WEB = lookup(query="survey dates")
HISTORY = lookup(tool="history_search", query="prior survey", days=70)
FOLLOWUP = lookup("impact", query="atlas use")
NEWS = ("summary", "background")
BLOG = ("background", "solution", "takeaway")


@pytest.fixture(scope="module")
def profiles():
    return ProfileRegistry.load(Path("profiles"), "tech-news")


@pytest.fixture
def session(profiles, tmp_path):
    """Use the production argument validators and intercept only tool execution."""
    def setup(*responses, languages=("en",), hits=1):
        ai = AsyncMock()
        ai.complete.side_effect = [
            json.dumps(reply) if isinstance(reply, dict) else reply for reply in responses
        ]
        tools = ToolRegistry(summaries_dir=tmp_path)

        async def search(request_id, block_id, tool, arguments, current_item=None):
            records = [
                {
                    "title": f"Record {index}",
                    "text": f"Observation {index}",
                    "url": f"https://archive.example/{request_id}/{index}",
                }
                for index in range(1, hits + 1)
            ]
            return ToolResult(request_id, block_id, tool, records)

        tools.execute = AsyncMock(side_effect=search)
        worker = ContentEnricher(
            ai, profiles, list(languages), tools=tools, console=Console(quiet=True)
        )
        return worker, ai.complete, tools.execute

    return setup


def test_ambiguous_citation_requires_specific_evidence_and_deduplicates(session):
    item = article()
    ambiguous = draft(*NEWS, background=["tool-1"])
    fixed = draft(*NEWS, background=["tool-1-2", "tool-1-2"])
    worker, generate, search = session(plan(WEB), ambiguous, fixed, hits=2)
    asyncio.run(worker._enrich_item(item))
    search.assert_awaited_once()
    assert generate.await_count == 3
    assert "tool-1-2" in generate.await_args.kwargs["user"]
    output = item.processing.artifacts["en"]
    lead, explanation = output.blocks
    assert lead.primary and lead.id == "summary"
    assert not explanation.primary
    assert explanation.source_refs == ["tool-1-2"]
    [citation] = output.sources
    assert citation.id == "tool-1-2"
    assert citation.title == "Record 2"
    assert citation.url == "https://archive.example/tool-1/2"


@pytest.mark.parametrize("languages", [("en",), ("en", "fr")])
@pytest.mark.parametrize("use_request_id", [False, True])
def test_combined_draft_uses_once_only_evidence_per_item(session, languages, use_request_id):
    item = article()
    suffix = "" if use_request_id else "-1"
    output = draft(*NEWS, "impact", background=["tool-1" + suffix], impact=["tool-2" + suffix])
    worker, generate, search = session(
        plan(HISTORY, FOLLOWUP), *[output for _ in languages], languages=languages
    )
    asyncio.run(worker._enrich_item(item))
    assert generate.await_count == 1 + len(languages)
    assert search.await_count == 2
    history, web = [request.kwargs for request in search.await_args_list]
    assert history["tool"] == "history_search" and history["current_item"] is item
    assert web["tool"] == "web_search"
    assert set(item.processing.artifacts) == set(languages)
    for lang, translated in item.processing.artifacts.items():
        assert lang == translated.language
        assert [block.source_refs for block in translated.blocks] == [[], ["tool-1-1"], ["tool-2-1"]]
        assert {source.id for source in translated.sources} == {"tool-1-1", "tool-2-1"}


@pytest.mark.parametrize("mistake", ["tool-1-1", "tool-1", "tool-99-1"])
def test_no_borrowing_evidence_from_a_different_block(session, mistake):
    item = article()
    invalid = draft(*NEWS, "impact", background=["tool-1-1"], impact=[mistake])
    worker, generate, search = session(plan(WEB, FOLLOWUP), invalid, invalid)
    with pytest.raises(ValueError, match="artifact"):
        asyncio.run(worker._enrich_item(item))
    assert generate.await_count == 3
    assert search.await_count == 2
    assert not item.processing.artifacts


@pytest.mark.parametrize(
    "unsafe, field",
    [
        (lookup("summary", query="do not execute"), "summary"),
        (lookup("invented", query="do not execute"), "invented"),
        (lookup(tool="history_search", query="map", days=366), "days"),
        (lookup(tool="history_search", query="map", days="7"), "days"),
        (lookup(tool="history_search", days=21), "query"),
        (lookup(query="  "), "query"),
    ],
)
def test_validate_the_whole_plan_before_executing_any_part(session, unsafe, field):
    item = article()
    worker, generate, search = session(plan(FOLLOWUP, unsafe), plan(WEB), draft(*NEWS))
    asyncio.run(worker._enrich_item(item))
    first, correction, composition = generate.await_args_list
    assert correction.kwargs["system"] == first.kwargs["system"]
    assert field in correction.kwargs["user"]
    assert correction.kwargs["user"] != first.kwargs["user"]
    assert "Observation 1" in composition.kwargs["user"]
    search.assert_awaited_once()
    assert search.await_args.kwargs["arguments"] == WEB["arguments"]
    assert search.await_args.kwargs["block_id"] == "background"


def test_ignore_invalid_arguments_on_redundant_local_search(session):
    repeated = lookup(tool="history_search", days=-1)
    worker, generate, search = session(plan(HISTORY, repeated), draft(*NEWS))
    asyncio.run(worker._enrich_item(article()))
    search.assert_awaited_once()
    assert search.await_args.kwargs["arguments"] == HISTORY["arguments"]
    assert generate.await_count == 2


@pytest.mark.parametrize(
    "broken",
    [{}, {"tool_request": []}, '{"tool_requests": [', {"tool_requests": "web_search"}],
)
def test_replan_if_requests_are_missing_or_malformed(session, broken):
    worker, generate, search = session(broken, plan(), draft(*NEWS))
    item = article()
    asyncio.run(worker._enrich_item(item))
    search.assert_not_awaited()
    assert generate.await_count == 3
    assert "en" in item.processing.artifacts


@pytest.mark.parametrize("broken", [plan(lookup("summary", query="map")), plan({}), "[]"])
def test_unresolved_invalid_plan_must_never_reach_tools(session, broken):
    worker, generate, search = session(broken, broken)
    with pytest.raises(ValueError, match="tool plan"):
        asyncio.run(worker._enrich_item(article()))
    assert generate.await_count == 2
    search.assert_not_awaited()


@pytest.mark.parametrize(
    "change", [{"id": "section"}, {"id": "solution"}, {"content": "\n "}, {"content": ""}]
)
def test_blog_needs_valid_distinct_sections_but_no_planning(session, change):
    item = article(profile="tech-blog")
    bad = draft(*BLOG)
    bad["blocks"][0].update(change)
    worker, generate, search = session(bad, draft(*BLOG))
    asyncio.run(worker._enrich_item(item))
    assert generate.await_count == 2
    search.assert_not_awaited()
    assert tuple(b.id for b in item.processing.artifacts["en"].blocks) == BLOG


@pytest.mark.parametrize("issue", ["blank", "missing", "citation", "untitled"])
def test_unsuccessful_refresh_invalidates_only_requested_language(session, issue):
    item = article()
    item.processing.artifacts = {
        lang: ContentArtifact(language=lang, title="Old draft") for lang in ("en", "ar")
    }
    invalid = draft(*NEWS)
    if issue == "blank":
        invalid["blocks"][1]["content"] = "   "
    elif issue == "missing":
        invalid["blocks"].pop()
    elif issue == "citation":
        invalid["blocks"][0]["source_refs"] = ["tool-1-1"]
    else:
        invalid["title"] = " "
    worker, generate, search = session(plan(WEB), invalid, invalid)
    with pytest.raises(ValueError, match="artifact"):
        asyncio.run(worker._enrich_item(item))
    assert list(item.processing.artifacts) == ["ar"]
    assert item.processing.artifacts["ar"].title == "Old draft"
    assert generate.await_count == 3
    search.assert_awaited_once()


def test_partial_failure_preserves_successful_artifact(session):
    worker, _, _ = session(plan(), draft(*NEWS), {}, {})
    good, bad = article("first"), article("second")
    report = asyncio.run(worker.enrich_batch([good, bad]))
    assert report.status == "partial_failure"
    assert report.succeeded_ids == [good.id]
    assert report.failed_ids == [bad.id]
    assert report.succeeded_count == report.failed_count == 1
    assert report.failures[bad.id]
    assert "en" in good.processing.artifacts
    assert not bad.processing.artifacts


def test_partial_translation_failure_does_not_commit_the_first_language(session):
    item = article()
    worker, generate, _ = session(plan(), draft(*NEWS), {}, {}, languages=("zh", "en"))
    with pytest.raises(ValueError, match="artifact"):
        asyncio.run(worker._enrich_item(item))
    assert generate.await_count == 4
    assert not item.processing.artifacts
