"""URL equivalence and data ownership before profile classification."""

import asyncio
from datetime import datetime, timezone

import httpx
import pytest

from src.models import Comment, ContentItem, RSSSourceConfig, profile_route_key
from src.processing.deduplication import deduplication_url_key, merge_cross_source_duplicates
from src.scrapers.base import URL_IS_FALLBACK_KEY
from src.scrapers.rss import RSSScraper


STORY = "https://journal.test/map"
STAMP = datetime(2024, 4, 2, tzinfo=timezone.utc)


def report(key, source="rss", body=None, **fields):
    return ContentItem(
        id=key, source_type=source, title=f"Dispatch {key}", content=body,
        url=fields.pop("url", STORY), published_at=STAMP, **fields
    )


@pytest.mark.parametrize(
    "url",
    [
        "HTTPS://JOURNAL.TEST:443/map/#part",
        STORY + "?utm_medium=message&UTM_Campaign=solstice",
        STORY + "?gclid=31&fbclid=15&twclid=q&dclid=8&msclkid=3",
        STORY + "?mc_cid=2&mc_eid=4&igshid=z&vero_id=33&_ga=4",
        STORY + "?%75tm_source=email&li_fat_id=5&ttclid=8",
    ],
)
def test_cosmetic_url_variations(url):
    assert deduplication_url_key(url) == deduplication_url_key(STORY)
    assert deduplication_url_key("http://journal.test:80") == deduplication_url_key("http://journal.test/")


@pytest.mark.parametrize(
    "different",
    ["http://journal.test/map", "https://journal.test:8080/map", "https://journal.test/Map",
     STORY + "?ref=rss", STORY + "?source=feed", STORY + "?version=1"],
)
def test_distinct_resources_have_distinct_keys(different):
    assert deduplication_url_key(different) != deduplication_url_key(STORY)


def test_query_multiplicity_and_order_survive_tracking_cleanup():
    mixed = STORY + "?id=B&utm_source=forum&id=A&language=zh#chapter"
    key = deduplication_url_key(mixed)
    assert key == deduplication_url_key(STORY + "?id=B&id=A&language=zh")
    assert key != deduplication_url_key(STORY + "?id=A&id=B&language=zh")
    assert key != deduplication_url_key(STORY + "?id=B&language=zh")


def test_route_partitions_merge_candidates_even_before_ai_classification():
    routes = [None, "auto", "tech-news", ["tech-news"], ["tech-news", "tech-blog"],
              ["tech-blog", "tech-news"], [" tech-news ", "tech-blog"]]
    assert len({profile_route_key(route) for route in routes}) == 5
    result = merge_cross_source_duplicates([
        report(str(i), profile=route) for i, route in enumerate(routes)
    ])
    assert len(result) == 5
    assert {profile_route_key(row.profile) for row in result} == {
        "auto", "tech-news", ("tech-news",), ("tech-news", "tech-blog"), ("tech-blog", "tech-news")
    }


@pytest.mark.parametrize("source_score", [0, 321, None])
def test_combine_feed_and_discussion_without_overwriting_editorial_metadata(source_score):
    discussion = report(
        "comments", "reddit", "Reader note", url=STORY + "/?utm_source=archive",
        metadata={"score": source_score, "category": "forum", "num_comments": 54},
        comments=[Comment(source_type="reddit", text="Any data?")],
    )
    article = report(
        "paper", body="A revised coastline survey with tidal measurements",
        metadata={"category": "coasts", "notes": ["checked"]},
        comments=[Comment(source_type="rss", text="See plate 2")],
    )
    records = [discussion, article]
    snapshot = [row.model_dump() for row in records]
    merged, = merge_cross_source_duplicates(records)
    assert merged.id == "paper"
    assert merged.content == article.content + "\n\n--- From reddit ---\nReader note"
    assert merged.comments == article.comments + discussion.comments
    assert merged.metadata["merged_sources"] == ["reddit", "rss"]
    assert merged.metadata["category"] == "coasts"
    assert merged.metadata["num_comments"] == 54
    assert "score" not in merged.metadata
    assert merge_cross_source_duplicates([merged]) == [merged]
    merged.comments[-1].text = "Changed"
    merged.metadata["notes"].append("edited")
    assert [row.model_dump() for row in records] == snapshot


@pytest.mark.parametrize("existing,expected", [(None, 16), (0, 0), (30, 30)])
def test_same_network_keeps_existing_scores_and_fills_gaps(existing, expected):
    main = report("lead", "hackernews", "Primary", metadata={"score": existing})
    brief = report("short", "hackernews", "Other", metadata={"score": 16, "channel": "ask"})
    result, = merge_cross_source_duplicates([main, brief])
    assert result.metadata["score"] == expected
    assert result.metadata["channel"] == "ask"
    assert result.metadata["merged_sources"] == ["hackernews"]


def test_comment_text_contributes_to_richness_and_is_not_copied_into_body():
    short = report("main", body="A full page")
    forum = report("thread", "hackernews", "Log", comments=[
        Comment(text="Detailed first hand observations", source_type="hackernews")
    ])
    result, = merge_cross_source_duplicates([short, forum, forum])
    assert result.id == "thread" and result.comments == forum.comments
    assert result.content.count("A full page") == 1
    assert "observations" not in result.content
    second, = merge_cross_source_duplicates([result, forum])
    assert second.comments == result.comments and second.content == result.content


def test_fallback_links_cannot_be_used_as_article_identifiers():
    items = [report(key, metadata={URL_IS_FALLBACK_KEY: True}) for key in ["x", "y"]]
    items.append(report("real"))
    copies = merge_cross_source_duplicates(items)
    assert {row.id for row in copies} == {"x", "y", "real"}
    assert all(row is not original for row in copies for original in items)


def test_rss_feed_url_is_a_fallback_for_both_linkless_entries():
    xml = """<rss version="2.0"><channel><title>Survey</title>
    <link>https://journal.test/</link><description>Coasts</description>
    <item><title>Bay</title><pubDate>Wed, 03 Apr 2024 13:00:00 GMT</pubDate></item>
    <item><title>Island</title><pubDate>Wed, 03 Apr 2024 14:00:00 GMT</pubDate></item>
    </channel></rss>"""

    async def read_feed():
        transport = httpx.MockTransport(lambda _: httpx.Response(200, text=xml))
        async with httpx.AsyncClient(transport=transport) as client:
            source = RSSSourceConfig(name="Survey", url="https://journal.test/rss")
            return await RSSScraper([source], client).fetch(STAMP)

    fetched = asyncio.run(read_feed())
    assert not fetched.failures
    assert len(fetched.items) == 2
    assert all(row.metadata[URL_IS_FALLBACK_KEY] for row in fetched.items)
    assert {row.title for row in merge_cross_source_duplicates(fetched.items)} == {"Bay", "Island"}
