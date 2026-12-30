import asyncio
from datetime import UTC, datetime
from hashlib import sha256
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import feedparser
import httpx
import pytest

from src.extractors import ExtractorRegistry
from src.models import SourceType
from src.scrapers.base import URL_IS_FALLBACK_KEY
from src.scrapers.rss import RSSScraper


OBSERVATION = (
    '<title>June map</title><guid isPermaLink="false">key</guid>'
    '<link>charts/1</link><author>Lin</author><category>planets</category>'
    '<description>Preview</description>'
)
SECOND = "<title>Atlas</title><link>/maps/2</link>"
INVALID = "<title>Broken</title><link>ftp://files.test/1</link>"
ATOM = (
    '<feed xmlns="http://www.w3.org/2005/Atom" xml:base="../maps/">'
    '<entry><id>one</id><link href="venus"/>'
    '<updated>2024-06-03T12:15:00+02:00</updated>'
    '<title type="html">&lt;i&gt;East&lt;/i&gt; &amp;amp; west</title>'
    '<summary>Brief</summary>{}</entry></feed>'
)


def reader_with(*outcomes):
    reader = SimpleNamespace(extract=AsyncMock(side_effect=outcomes))
    return SimpleNamespace(get=Mock(return_value=reader)), reader.extract


def test_stable_source_identity_and_utc_publication_time(read_rss, rss_document):
    doc = rss_document(OBSERVATION, SECOND)
    result = read_rss(doc, category="astronomy", profile="night")
    assert result.status == "success" and result.successful == 1
    story, atlas = result.items
    assert story.id == "rss:bulletin.test_sky_feed.xml:2c70e12b7a0646f9"
    assert story.id != atlas.id
    assert [row.id for row in read_rss(doc).items] == [story.id, atlas.id]
    assert story.source_type == SourceType.RSS and story.profile == "night"
    assert story.published_at == datetime(2024, 6, 3, 10, 15, tzinfo=UTC)
    assert story.author == "Lin" and atlas.author == "Sky"
    assert story.metadata == {"feed_name": "Sky", "category": "astronomy", "tags": ["planets"]}


@pytest.mark.parametrize("document", [
    "<rss version='2.0'><channel/></rss>",
    "<feed xmlns='http://www.w3.org/2005/Atom'/>",
    "<rss><channel><item><title>Undated</title></item></channel></rss>",
    ATOM.format(""),
])
def test_no_recent_entries_counts_as_successful_fetch(read_rss, document):
    result = read_rss(document, since=datetime(2025, 1, 1, tzinfo=UTC))
    assert result.status == "empty" and result.successful == 1
    assert not result.items and not result.failures


@pytest.mark.parametrize("entries", [(INVALID, SECOND, INVALID), (INVALID, INVALID)])
def test_bad_links_are_individually_reported(read_rss, rss_document, entries, caplog):
    result = read_rss(rss_document(*entries))
    valid = SECOND in entries
    assert result.status == ("partial_failure" if valid else "failure")
    assert result.successful == int(valid)
    assert [story.title for story in result.items] == (["Atlas"] if valid else [])
    errors = {f"Sky/entry:{i}" for i, fragment in enumerate(entries, 1) if fragment == INVALID}
    assert set(result.failures) == errors
    for key, message in result.failures.items():
        assert key in caplog.text
        assert "ValidationError" in message and "\n" not in message


@pytest.mark.parametrize("damage", ["date", "tags"])
def test_entry_conversion_failure_preserves_other_items(
    damage, monkeypatch, read_rss, rss_document,
):
    if damage == "date":
        original_date = RSSScraper._parse_date

        def date(self, entry):
            if entry.title == "Atlas":
                raise ValueError("damaged timestamp")
            return original_date(self, entry)

        monkeypatch.setattr(RSSScraper, "_parse_date", date)
    else:
        original_parse = feedparser.parse

        def parse(data, **options):
            parsed = original_parse(data, **options)
            parsed.entries[1]["tags"] = [None]
            return parsed

        monkeypatch.setattr(feedparser, "parse", parse)

    result = read_rss(rss_document(OBSERVATION, SECOND))
    assert result.status == "partial_failure"
    assert [item.title for item in result.items] == ["June map"]
    assert list(result.failures) == ["Sky/entry:2"]


@pytest.mark.parametrize("failure", ["malformed", "parser", "http"])
def test_unreadable_feed_is_one_source_failure(failure, monkeypatch, read_rss):
    if failure == "parser":
        monkeypatch.setattr(feedparser, "parse", Mock(side_effect=ValueError("bad encoding")))
    if failure == "http":
        report = read_rss(lambda r: httpx.Response(502))
    else:
        report = read_rss(b"not a feed")
    assert report.status == "failure" and report.successful == 0
    assert list(report.failures) == ["Sky"]
    assert not report.items


def test_extractor_failure_is_a_concise_entry_warning(read_rss, rss_document, caplog):
    registry, extract = reader_with(RuntimeError("page closed\nverbose details"), "Atlas index")
    result = read_rss(
        rss_document(OBSERVATION, SECOND), registry=registry, content_extractor="cloud"
    )
    assert result.status == "partial_failure"
    assert result.failures == {"Sky/entry:1": "RuntimeError: page closed"}
    assert "Sky/entry:1" in caplog.text and "verbose details" not in caplog.text
    assert extract.await_count == 2
    assert [story.content for story in result.items] == ["Atlas index"]


def test_extractor_cancellation_is_propagated(read_rss, rss_document):
    registry, _ = reader_with(asyncio.CancelledError())
    with pytest.raises(asyncio.CancelledError):
        read_rss(rss_document(OBSERVATION), registry=registry, content_extractor="reader")


@pytest.mark.parametrize(("response", "expected"), [
    (None, "Full article from the feed."), ("Short", "Short"),
])
def test_full_body_wins_over_excerpt_unless_extracted(read_rss, rss_document, response, expected):
    registry, _ = reader_with(response)
    doc = rss_document(
        OBSERVATION + "<content:encoded><![CDATA[<p>Full article from the feed.</p>]]></content:encoded>"
    )
    result = read_rss(doc, registry=registry, content_extractor="reader")
    assert result.items[0].content == expected
    fallback = read_rss(doc, registry=ExtractorRegistry({}), content_extractor="unknown")
    assert fallback.items[0].content == "Full article from the feed."


@pytest.mark.parametrize(("document", "location", "expected"), [
    ("rss", None, "https://mirror.test/2024/sky/charts/1"),
    ("rss", "../batch/feed.xml", "https://mirror.test/2024/batch/charts/1"),
    ("rss", "https://alternate.test/index.rss", "https://alternate.test/charts/1"),
    ("atom", None, "https://mirror.test/2024/maps/venus"),
])
def test_article_and_extractor_share_final_base_url(
    read_rss, rss_document, document, location, expected,
):
    body = rss_document(OBSERVATION) if document == "rss" else ATOM.format("")
    registry, extract = reader_with(None)

    def publish(request):
        if request.url.host == "bulletin.test":
            return httpx.Response(302, headers={"location": "https://mirror.test/2024/sky/index"})
        headers = {"content-location": location} if location else {}
        return httpx.Response(200, headers=headers, content=body)

    report = read_rss(publish, registry=registry, content_extractor="page")
    story, = report.items
    assert str(story.url) == expected
    assert extract.await_args.args[0] == expected
    assert story.id == read_rss(body, headers={"content-location": location} if location else {}).items[0].id


@pytest.mark.parametrize(("content", "expected"), [
    ('<content type="text">&lt;b&gt;visible&lt;/b&gt; &amp;amp; plain</content>',
     "<b>visible</b> &amp; plain"),
    ('<content type="application/xhtml+xml; charset=utf-8">'
     '<div xmlns="http://www.w3.org/1999/xhtml"><b>Morning map</b></div></content>',
     "Morning map"),
    ('<content type="image/png">aGVsbG8gd29ybGQ=</content>', "Brief"),
])
def test_atom_title_and_body_types_are_independent(read_rss, content, expected):
    story, = read_rss(ATOM.format(content)).items
    assert story.title == "East & west"
    assert story.content == expected
    assert story.published_at == datetime(2024, 6, 3, 10, 15, tzinfo=UTC)
    assert str(story.url) == "https://bulletin.test/maps/venus"
    assert story.id.endswith(":" + sha256(b"maps/one").hexdigest()[:16])


@pytest.mark.parametrize(("field", "expected"), [
    ({"value": "a longer note"}, "a longer note"),
    ({"value": "<b>note</b>", "type": "html"}, "Brief"),
    ({"value": "other", "type": "text/plain"}, "other"),
    ({"value": "# Headline", "type": "Text/Markdown; charset=utf-8"}, "# Headline"),
    ({"value": "<b>Headline</b>", "type": "application/xhtml+xml"}, "Headline"),
    ({"value": "opaque payload", "type": "application/json"}, "Brief"),
    ({"value": "encoded payload", "type": "image/png"}, "Brief"),
    ({"value": "encoded payload", "type": None}, "Brief"),
    ({"value": 17, "type": "text/plain"}, "Brief"),
    ({}, "Brief"),
])
def test_best_readable_candidate(field, expected):
    article = {"summary": "Brief", "description": "Ad", "content": [{"value": "B"}, field]}
    assert RSSScraper([], None)._extract_content(article) == expected


def test_description_can_be_the_most_informative_field():
    article = {"description": "Extended description", "summary": "Short", "content": "bad"}
    assert RSSScraper([], None)._extract_content(article) == "Extended description"


def test_fallback_urls_are_public_and_query_variants_keep_distinct_ids(read_rss, rss_document):
    body = rss_document("<title>First</title>", "<title>Second</title>", OBSERVATION)
    groups = []
    for suffix in ("north", "south"):
        source = f"https://reader:fixture@bulletin.test/sky/feed.xml?scope={suffix}#private"
        report = read_rss(body, url=source)
        first, second, linked = report.items
        assert first.id != second.id
        for item in [first, second]:
            assert item.metadata[URL_IS_FALLBACK_KEY] is True
            assert str(item.url) == "https://bulletin.test/sky/feed.xml"
        assert not linked.metadata.get(URL_IS_FALLBACK_KEY)
        for item in report.items:
            assert all(part not in item.id for part in ("fixture", "reader", suffix, "scope", "private"))
        groups.append({story.id for story in report.items})
    assert groups[0].isdisjoint(groups[1])


def test_query_substitution_keeps_values_out_of_failure_message(monkeypatch, read_rss):
    monkeypatch.setenv("RADAR_FIXTURE_TOKEN", "sentinel-123")
    observed = []

    def deny(request):
        observed.append(request.url.params["grant"])
        return httpx.Response(401)

    result = read_rss(deny, url="https://bulletin.test/sky/feed.xml?grant=${RADAR_FIXTURE_TOKEN}")
    assert observed == ["sentinel-123"]
    reason = result.failures["Sky"]
    assert "401" in reason and "bulletin.test/sky/feed.xml" in reason
    assert "sentinel-123" not in reason and "grant=" not in reason
