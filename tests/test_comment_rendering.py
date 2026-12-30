"""Display contracts for native and imported discussion threads."""

import pytest

from src.models import Comment, SourceType
from src.processing.content import comment_identity, render_comments, render_visible_content


@pytest.mark.parametrize(
    "platform,expected",
    [
        ("reddit", "[Tao (17 pts)]: Map\n\n[anon (0 pts)]: Scale"),
        ("twitter", "[@Tao | ❤️ 17 | 💬 5] Map\n[@unknown | ❤️ 0 | 💬 0] Scale"),
        ("hackernews", "[Tao]: Map\n\n[anon]: Scale"),
        (None, "[Tao]: Map\n\n[anon]: Scale"),
    ],
)
def test_author_metrics_and_paragraphs(platform, expected):
    thread = [
        Comment(source_type=platform, text="Map", author="Tao", score=17, replies=5),
        Comment(source_type=platform, text="Scale"),
    ]
    assert render_comments(iter(thread)) == expected


@pytest.mark.parametrize("primary", [None, SourceType.HACKERNEWS, SourceType.RSS])
def test_attribution_changes_only_when_a_new_thread_starts(primary):
    comments = [
        Comment(source_type="hackernews", text="North"),
        Comment(source_type="reddit", text="East", score=-2),
        Comment(source_type="reddit", text="South"),
        Comment(source_type="hackernews", text="West"),
    ]
    expected = (
        "[anon]: North\n\n--- From reddit ---\n[anon (-2 pts)]: East"
        "\n\n[anon (0 pts)]: South\n\n--- From hackernews ---\n[anon]: West"
    )
    if primary == SourceType.RSS:
        expected = "--- From hackernews ---\n" + expected
    assert render_comments(comments, primary) == expected
    assert render_visible_content("Compass", comments, primary) == (
        "Compass\n\n--- Top Comments ---\n\n" + expected
    )


@pytest.mark.parametrize("body", [None, "", "  ", "  Latitude\n"])
def test_optional_body_and_empty_thread(body):
    cleaned = (body or "").strip()
    assert render_comments([]) == ""
    assert render_visible_content(body, []) == cleaned
    expected = "--- Top Comments ---\n\n--- From reddit ---\n[anon (0 pts)]: Drift"
    thread = [Comment(text="Drift", source_type="reddit")]
    assert render_visible_content(body, thread, SourceType.RSS) == (
        (cleaned + "\n\n" if cleaned else "") + expected
    )


def test_changing_popularity_preserves_identity():
    reply = Comment(text="High tide", author="Lin", source_type="reddit")
    updated = reply.model_copy(update={"score": 8, "replies": 12})
    assert comment_identity(reply) == (SourceType.REDDIT, "Lin", "High tide")
    assert comment_identity(updated) == comment_identity(reply)
