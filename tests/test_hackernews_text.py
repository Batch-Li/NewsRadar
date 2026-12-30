"""Hacker News text and discussion fields in the public item model."""

from datetime import datetime, timezone

import pytest

from src.models import Comment, HackerNewsConfig, SourceType
from src.scrapers.hackernews import HackerNewsScraper


@pytest.fixture
def parse():
    reader = HackerNewsScraper(HackerNewsConfig(profile="research"), None)

    def story(*, reply, **extra):
        data = {
            "id": 680,
            "by": "lin",
            "title": "Ask HN: Buses &amp; trains?",
            "type": "story",
            "time": 1735689600,
            "score": 132,
            "descendants": 4,
            **extra,
        }
        return reader._parse_story(data, [{"id": 681, "by": "mei", "text": reply}])

    return story


def test_entities_and_inline_markup_belong_to_their_respective_fields(parse):
    post = parse(
        text='See <a href="https://rail.example/">tables</a> &amp; <i>maps</i>.',
        reply="It&#x27;s <b>10</b> &lt; 15.",
    )
    assert post.title == "Ask HN: Buses & trains?"
    assert post.content == "See tables & maps."
    assert post.comments == [
        Comment(text="It's 10 < 15.", author="mei", source_type=SourceType.HACKERNEWS)
    ]
    assert post.metadata["comment_count"] == 1
    assert post.metadata["descendants"] == 4
    assert post.published_at == datetime(2025, 1, 1, tzinfo=timezone.utc)
    assert str(post.url) == post.metadata["discussion_url"] == "https://news.ycombinator.com/item?id=680"
    assert post.profile == "research"


def test_external_link_can_have_a_discussion_without_a_body(parse):
    post = parse(url="https://rail.example/timetable", reply="A new stop!")
    assert str(post.url) == "https://rail.example/timetable"
    assert post.content is None
    assert post.comments[0].text == "A new stop!"
    assert post.metadata["discussion_url"].endswith("item?id=680")


@pytest.mark.parametrize("length", [500, 501, 1200])
def test_limit_applies_only_to_comment_text(parse, length):
    post = parse(text="路" * 800, reply="車" * length)
    assert post.content == "路" * 800
    assert post.comments[0].text == ("車" * 500 if length == 500 else "車" * 497 + "...")


def test_html_paragraphs_with_implicit_end_tags(parse):
    post = parse(text="Red<p>Green<p>Blue", reply="North<p>South")
    assert post.content == "Red\n\nGreen\n\nBlue"
    assert post.comments[0].text == "North\n\nSouth"
