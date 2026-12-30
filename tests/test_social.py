"""Shared contracts for rendering posts and merging independent feed requests."""

import asyncio
from datetime import datetime, timezone

import pytest

from src.common.datetime import ensure_utc, parse_timestamp
from src.models import ContentItem, SourceType
from src.scrapers import social


MIDNIGHT = datetime(2025, 1, 1, tzinfo=timezone.utc)


@pytest.mark.parametrize("lead", [
    "New at @sky.天气.中国 today.",
    "Level rose by 1.25 cm!",
    "Open https://tide.test/current.html now?",
    "杭州今天有雨。",
    "明天呢？",
])
def test_sentence_break_ignores_periods_inside_names_and_numbers(lead):
    assert social.post_title(lead + " More" * 25) == lead


def test_telegram_sentence_boundary_and_plain_text_fallback():
    text = "Updated. Still raining! 今天有雨。"
    assert social.post_title(text + "细节" * 60, cjk_only=True) == text
    assert social.post_title("a" * 81) == "a" * 80
    assert social.post_title(" \n ", "backup") == "backup"
    assert social.post_title("Short. Still short.\nOther") == "Short. Still short."


def test_tweet_length_limit_excludes_handle():
    assert social.tweet_title("abc", "ice\nrink") == "@abc: ice rink"
    for n in (50, 51):
        suffix = "..." if n > 50 else ""
        assert social.tweet_title("abc", "x" * n) == "@abc: " + "x" * 50 + suffix


@pytest.mark.parametrize(("value", "expected"), [
    ("004", 4), (2, 2), (None, 0), ("unknown", 0), ([], 0),
])
def test_untrusted_counter(value, expected):
    assert social.count_or_zero(value) == expected


def test_card_text_uses_selected_link_only():
    url = "https://tidal.test/23"
    card = {"title": " Gauge ", "description": " rising ", "url": "https://other.test/"}
    assert social.card_text(card, url) == "Gauge\nrising\n" + url
    assert social.card_text({}, url) == url


@pytest.mark.parametrize("raw", [
    "2025-01-01T08:00:00+08:00", "2024-12-31T22:00:00-02:00",
    "2025-01-01T00:00:00Z", datetime(2025, 1, 1),
])
def test_timestamp_is_in_utc(raw):
    parsed = parse_timestamp(raw)
    assert parsed == MIDNIGHT and parsed.utcoffset().total_seconds() == 0
    assert ensure_utc(MIDNIGHT.replace(tzinfo=None)) == MIDNIGHT


@pytest.mark.parametrize("invalid", [None, {}, "not a time", "2025-02-30T00:00:00Z"])
def test_bad_dates_do_not_gain_a_publication_time(invalid):
    assert parse_timestamp(invalid) is None


def test_repost_dates_omit_unknown_values():
    assert social.repost_metadata(None, MIDNIGHT) == {"reposted_at": MIDNIGHT.isoformat()}
    assert social.repost_metadata(MIDNIGHT, None) == {"original_published_at": MIDNIGHT.isoformat()}
    assert social.repost_metadata(None, None) == {}


def test_first_feed_wins_per_profile_even_if_it_finishes_late():
    async def feed(label, route):
        if label == "first":
            await asyncio.sleep(0)
        if label == "offline":
            raise ValueError("bad timeline")
        return [ContentItem(
            id="post:12", source_type=SourceType.BLUESKY, title=label,
            url="https://tidal.test/12", published_at=MIDNIGHT, profile=route,
        )]

    choices = [("first", "weather"), ("offline", None), ("later", "weather"), ("new", "city")]
    result = asyncio.run(social.collect_feeds([(k, feed(k, p)) for k, p in choices]))
    assert result.status == "partial_failure" and result.successful == 3
    assert set(result.failures) == {"offline"}
    assert "bad timeline" in result.failures["offline"]
    assert [(i.title, i.profile) for i in result.items] == [("first", "weather"), ("new", "city")]
