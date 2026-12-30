"""A model proposes clusters. Selection and attribution stay deterministic."""

import asyncio
from datetime import datetime, timezone
from io import StringIO
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from rich.console import Console

from src.ai.errors import AIProviderUnavailableError
from src.cli.icons import get_icons
from src.models import Comment, Config, ContentItem
from src.processing.content import render_visible_content
from src.processing.deduplication import merge_content, merge_topic_groups
from src.processing.selection import DigestSelector


def clip(code, score, source="rss", body=None, comments=()):
    return ContentItem(
        id=code, title=f"[/green] {code}", source_type=source,
        url=f"https://station.test/{code}", content=body, comments=list(comments),
        published_at=datetime(2024, 2, 28, tzinfo=timezone.utc),
        processing={
            "classification": {"profile": "science-news", "method": "ai_match"},
            "analysis": {"score": score, "summary": f"Study {code}", "reason": "Fieldwork", "tags": ["ice"]},
        },
    )


def select(rows, answer):
    config = Config(ai={"provider": "openai", "model": "test", "api_key_env": "UNUSED"}, sources={})
    endpoint = AsyncMock()
    if isinstance(answer, Exception):
        endpoint.side_effect = answer
    else:
        endpoint.return_value = answer
    analyzer = SimpleNamespace(client=SimpleNamespace(complete=endpoint))
    log = StringIO()
    selector = DigestSelector(config, Console(file=log, width=160), get_icons("ascii"), lambda: analyzer)
    selected = asyncio.run(selector.merge_topic_duplicates(rows))
    endpoint.assert_awaited_once()
    return selected, log.getvalue(), endpoint.await_args


@pytest.mark.parametrize("indices", ["0,1", "1,0"])
def test_model_cannot_override_scores_and_markup_is_literal(indices):
    rows = [clip("drift", 6), clip("fjord", 9)]
    selected, output, call = select(rows, '{"duplicates":[[' + indices + ']]}')
    assert [row.id for row in selected] == ["fjord"]
    assert "[/green] fjord" in output and "[/green] drift" in output
    prompt = " ".join(str(value) for value in (*call.args, *call.kwargs.values()))
    assert "Study drift" in prompt and "ice" in prompt and "Study fjord" in prompt


@pytest.mark.parametrize("answer", ["{broken", "[]", "{}", '{"duplicates":[]}', TimeoutError("[/red] late")])
def test_inconclusive_answers_leave_the_candidates_intact(answer):
    rows = [clip("fjord", 8), clip("peak", 7)]
    original = [row.model_dump() for row in rows]
    selected, output, _ = select(rows, answer)
    assert [row.model_dump() for row in selected] == original
    if isinstance(answer, TimeoutError):
        assert "[/red] late" in output


def test_account_unavailability_aborts_selection():
    with pytest.raises(AIProviderUnavailableError, match="offline"):
        select([clip("fjord", 8), clip("ice", 6)], AIProviderUnavailableError("offline"))


@pytest.mark.parametrize(
    "groups,expected",
    [
        ([[3, 1], [2, 0], [2, 3]], ["peak"]),
        ([[0, 1], [2, 3]], ["peak", "tide"]),
        ([[0, -1, 8, "1", True, 1.0]], ["ice", "peak", "tide", "bay"]),
        ([[0, 0, 3, None], [1], False], ["ice", "peak", "tide"]),
        ({"0": [1, 2]}, ["ice", "peak", "tide", "bay"]),
        (None, ["ice", "peak", "tide", "bay"]),
    ],
)
def test_overlaps_and_malformed_indices(groups, expected):
    rows = [clip("ice", 6), clip("peak", 10), clip("tide", 8), clip("bay", None)]
    assert [row.id for row in merge_topic_groups(rows, groups)] == expected


def test_stable_order_for_equal_scores():
    rows = [clip(code, 5) for code in ("north", "east", "south")]
    assert merge_topic_groups(rows, [[2, 0]]) == rows[:2]


def test_body_and_comment_channels_remain_distinct_on_repeated_merge():
    native = Comment(text="Melting?", source_type="reddit", author="Kai", score=2)
    other = Comment(text="Freezing.", source_type="hackernews", author="Jo")
    main = clip("north", 9, "reddit", "Ice sheet", [native])
    extra = clip("south", 5, "hackernews", "Snow pack", [other])
    selected, _, _ = select([main, extra], '{"duplicates":[[0,1]]}')
    merged, = selected
    assert merged.content == "Ice sheet\n\n--- From hackernews ---\nSnow pack"
    assert merged.comments == [native, other]
    before = merged.model_dump()
    merge_content(merged, extra)
    assert merged.model_dump() == before


def test_discussion_only_merge_preserves_attribution_and_distinct_speakers():
    original = Comment(text="Agreed", source_type="reddit", author="Rae", score=4)
    copies = [
        original.model_copy(update={"score": 5}),
        Comment(text="Agreed", source_type="reddit", author="Ed"),
        Comment(text="Agreed", source_type="hackernews", author="Rae"),
        Comment(text="More info", source_type="hackernews", author="Rae"),
    ]
    lead = clip("beach", 9, "reddit", "Wind erosion", [original])
    extra = clip("sky", 6, "hackernews", comments=copies)
    result, = merge_topic_groups([lead, extra], [[1, 0]])
    assert result.content == "Wind erosion"
    assert result.comments == [original, *copies[1:]]
    text = render_visible_content(result.content, result.comments, result.source_type)
    assert text.count("--- From hackernews ---") == 1
    assert text.index("Top Comments") < text.index("From hackernews") < text.index("More info")
