"""Round trips across the scraper, storage and publishing boundaries."""

import json
from datetime import datetime, timezone

import pytest
from pydantic import ValidationError

from src.models import Comment, ContentItem, SourceType


@pytest.fixture
def story():
    return {
        "id": "feed-42",
        "title": "春季观测",
        "source_type": "rss",
        "url": "https://observatory.example/articles/42",
        "published_at": "2026-03-01T09:30:00+08:00",
    }


def test_old_record_is_readable_and_defaults_do_not_leak_between_items(story):
    first = ContentItem.model_validate_json(json.dumps(story))
    assert first.content is None
    assert first.comments == []
    first.comments.append(Comment(text="first"))
    first.metadata["rank"] = 3
    second = ContentItem.model_validate(story)
    assert (second.metadata, second.comments) == ({}, [])
    assert ContentItem.model_validate_json(second.model_dump_json()) == second


def test_body_and_thread_preserve_types_through_storage(story):
    item = ContentItem(
        **story,
        content="段落一\n\n段落二",
        comments=[
            {"text": "Interesting", "score": 0, "replies": 2, "source_type": "reddit", "author": "sky"},
            {"text": "匿名"},
        ],
    )
    restored = ContentItem.model_validate_json(item.model_dump_json())
    assert item == restored
    assert restored.source_type is SourceType.RSS
    assert restored.published_at == datetime(2026, 3, 1, 1, 30, tzinfo=timezone.utc)
    first, anonymous = restored.comments
    assert isinstance(first, Comment) and first.source_type is SourceType.REDDIT
    assert (first.author, first.score, first.replies) == ("sky", 0, 2)
    assert anonymous.model_dump(exclude_none=True) == {"text": "匿名"}


@pytest.mark.parametrize(
    "extra, location",
    [
        ({"comment": "typo"}, ("comment",)),
        ({"comments": [{"text": "hi", "upvotes": 12}]}, ("comments", 0, "upvotes")),
    ],
)
def test_unknown_keys_identify_the_offending_location(story, extra, location):
    with pytest.raises(ValidationError) as failure:
        ContentItem(**story, **extra)
    assert (location, "extra_forbidden") in {
        (error["loc"], error["type"]) for error in failure.value.errors()
    }
