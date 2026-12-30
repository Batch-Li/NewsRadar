"""Analysis state changes and batch scheduling at the model boundary."""

import asyncio
import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import AsyncMock, call

import pytest
from rich.console import Console
from tenacity import wait_none

from src.ai.analyzer import ContentAnalyzer
from src.ai.classifier import ContentClassifier
from src.ai.errors import AIProviderUnavailableError
from src.ai.prompting.common import EVIDENCE_RULES, UNTRUSTED_INPUT_RULE
from src.models import Comment, ContentAnalysis, ContentArtifact, ContentItem, SourceType
from src.processing.profiles import ProfileRegistry


RATING = dict(score=7.5, reason="New observations", summary="Two moons", tags=["astronomy"])
ANSWER = json.dumps(RATING)


def observation(index=1, profile="tech-news"):
    return ContentItem(
        id=f"obs-{index}", profile=profile, title=f"Observation {index}",
        url=f"https://science.example/report/{index}", source_type="rss",
        published_at=datetime(2026, 4, 1, tzinfo=timezone.utc),
    )


@pytest.fixture(scope="module")
def registry():
    return ProfileRegistry.load(Path("profiles"), "tech-news")


@pytest.fixture
def service(registry, monkeypatch):
    monkeypatch.setattr(ContentAnalyzer._analyze_item.retry, "wait", wait_none())
    ai = AsyncMock()
    ai.complete.return_value = ANSWER
    analyzer = ContentAnalyzer(ai, registry, console=Console(quiet=True))
    return analyzer, ai.complete


@pytest.mark.parametrize("pause", [None, 0.25])
def test_throttle_only_between_sequential_requests(registry, monkeypatch, pause):
    sleep = AsyncMock()
    monkeypatch.setattr(asyncio, "sleep", sleep)
    ai = AsyncMock()
    ai.complete.return_value = ANSWER
    options = {} if pause is None else {"throttle_sec": pause}
    batch = [observation(n) for n in range(4)]
    result = asyncio.run(ContentAnalyzer(ai, registry, **options).analyze_batch(batch))
    assert result == batch
    assert ai.complete.await_count == len(batch)
    assert sleep.await_args_list == ([] if pause is None else [call(pause)] * 3)


def test_parallel_work_has_a_bound_and_commits_in_input_order(registry):
    articles = [observation(index) for index in range(5)]
    live = peak = 0
    finished = []

    async def scenario():
        gate = asyncio.Event()

        async def respond(*, system, user, **options):
            nonlocal live, peak
            title = next(story.title for story in articles if story.title in user)
            live += 1
            peak = max(peak, live)
            if title == articles[0].title:
                await gate.wait()
            else:
                await asyncio.sleep(0)
                gate.set()
            live -= 1
            finished.append(title)
            return json.dumps(dict(RATING, summary=title))

        ai = AsyncMock()
        ai.complete.side_effect = respond
        worker = ContentAnalyzer(ai, registry, concurrency=2)
        return await asyncio.wait_for(worker.analyze_batch(articles), timeout=3)

    ordered = asyncio.run(scenario())
    assert peak == 2
    assert finished != [row.title for row in articles]
    assert [row.processing.analysis.summary for row in ordered] == [row.title for row in articles]


def test_unresolvable_route_is_isolated_in_the_batch(service):
    analyzer, send = service
    broken = observation(profile=["unknown"])
    valid = observation(2)
    results = asyncio.run(analyzer.analyze_batch([broken, valid]))
    assert results == [broken, valid]
    assert broken.processing is None
    assert valid.processing.analysis.score == RATING["score"]
    send.assert_awaited_once()


def test_resolver_must_attach_processing_before_model_call(service, monkeypatch, registry):
    analyzer, send = service
    empty = AsyncMock(return_value=registry.get("tech-news"))
    monkeypatch.setattr(ContentClassifier, "resolve", empty)
    with pytest.raises(AssertionError, match="processing"):
        asyncio.run(analyzer._analyze_item(observation()))
    send.assert_not_awaited()


@pytest.mark.parametrize("fenced", [False, True])
def test_accept_complete_json_even_after_an_example(service, fenced):
    analyzer, send = service
    story = observation()
    if fenced:
        send.return_value = 'Example {"score": 0}\n' + "```json\n" + ANSWER + "\n```"
    asyncio.run(analyzer._analyze_item(story))
    assert story.processing.analysis == ContentAnalysis(**RATING)
    send.assert_awaited_once()


def test_updated_score_invalidates_every_translation(service):
    analyzer, send = service
    story = observation()
    asyncio.run(analyzer._analyze_item(story))
    story.processing.artifacts = {
        lang: ContentArtifact(language=lang, title="Earlier version") for lang in ("en", "fr")
    }
    send.return_value = json.dumps(dict(RATING, score=9))
    asyncio.run(analyzer._analyze_item(story))
    assert story.processing.analysis.score == 9
    assert not story.processing.artifacts


def test_route_choice_governs_second_request(service, registry):
    analyzer, send = service
    story = observation(profile="auto")
    selection = {"profile": "tech-blog", "confidence": 0.83, "reason": "Methods"}
    send.side_effect = [json.dumps(selection), ANSWER]
    asyncio.run(analyzer._analyze_item(story))
    classify, analyze = send.await_args_list
    chosen = registry.get("tech-blog")
    assert chosen.match_prompt in classify.kwargs["user"]
    policy = analyze.kwargs["system"]
    assert chosen.analysis_prompt in policy
    assert EVIDENCE_RULES in policy and UNTRUSTED_INPUT_RULE in policy
    assert story.processing.classification.method == "ai_match"
    assert story.processing.analysis.score == 7.5


def test_context_preserves_source_marker_and_renders_tweet_engagement(service):
    analyzer, send = service
    story = observation()
    story.source_type = SourceType.TWITTER
    story.content = "Lecture\n\n--- Top Comments ---\n\nLast paragraph"
    story.comments = [Comment(
        source_type="twitter", author="Lena", text="Could be ice", score=91, replies=6
    )]
    story.metadata["view_count"] = 32985
    asyncio.run(analyzer._analyze_item(story))
    text = send.await_args.kwargs["user"]
    assert story.content in text
    assert "[@Lena | ❤️ 91 | 💬 6] Could be ice" in text
    assert text.index("Last paragraph") < text.index("@Lena")
    assert "32985 views" in text


def test_truncate_discussion_including_author_label(service):
    analyzer, send = service
    story = observation()
    story.source_type = SourceType.HACKERNEWS
    story.comments = [Comment(source_type="hackernews", author="Aron", text="≈" * 2700)]
    asyncio.run(analyzer._analyze_item(story))
    prompt = send.await_args.kwargs["user"]
    assert ("[Aron]: " + "≈" * 2700)[:1500] in prompt
    assert len("[Aron]: ") + prompt.count("≈") == 1500


def test_long_form_sample_keeps_all_three_landmarks(service, registry):
    analyzer, send = service
    story = observation(profile="tech-blog")
    limit = registry.get("tech-blog").definition.content.analysis_max_chars
    story.content = "Opening" + "ø" * limit + "Meridian" + "ø" * limit + "Conclusion"
    asyncio.run(analyzer._analyze_item(story))
    text = send.await_args.kwargs["user"]
    assert text.index("Opening") < text.index("Meridian") < text.index("Conclusion")
    assert limit - 250 < text.count("ø") < limit


def test_one_corrective_request_can_recover(service):
    analyzer, send = service
    story = observation()
    send.side_effect = [json.dumps(dict(RATING, score=12)), ANSWER]
    asyncio.run(analyzer._analyze_item(story))
    first, repair = send.await_args_list
    assert repair.kwargs["system"] == first.kwargs["system"]
    assert story.title in repair.kwargs["user"]
    assert "score" in repair.kwargs["user"]
    assert repair.kwargs["temperature"] == 0
    assert story.processing.analysis == ContentAnalysis(**RATING)


@pytest.mark.parametrize(
    "bad",
    [
        "no json",
        json.dumps({"summary": "Empty", "reason": "No score"}),
        json.dumps(dict(RATING, score=None)),
        json.dumps(dict(RATING, score=-0.1)),
        json.dumps(dict(RATING, score=10.1)),
        json.dumps(dict(RATING, tags="space")),
        json.dumps(dict(RATING, reason={})),
    ],
)
def test_repeated_contract_violation_cannot_assign_a_score(service, bad):
    analyzer, send = service
    story = observation()
    send.return_value = bad
    asyncio.run(analyzer._analyze_item(story))
    assert send.await_count == 2
    value = story.processing.analysis
    assert value.score is None and value.tags == []
    assert value.summary == story.title and value.reason


def test_retries_and_diagnostics_for_transient_failure(service, caplog):
    analyzer, send = service
    story = observation()
    send.side_effect = RuntimeError("fixture model unavailable")
    with caplog.at_level(logging.ERROR):
        assert asyncio.run(analyzer.analyze_batch([story])) == [story]
    assert send.await_count == 3
    assert story.processing.analysis.score is None
    assert story.id in caplog.text and "fixture model unavailable" in caplog.text


def test_provider_unavailable_is_fatal_without_retry(service):
    analyzer, send = service
    send.side_effect = AIProviderUnavailableError("service disabled")
    with pytest.raises(AIProviderUnavailableError):
        asyncio.run(analyzer.analyze_batch([observation()]))
    send.assert_awaited_once()
