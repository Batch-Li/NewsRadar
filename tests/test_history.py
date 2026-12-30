"""History search over old and current digest formats, using local fixtures."""

import asyncio
from datetime import date, datetime, timedelta, timezone
from unittest.mock import Mock

import pytest

from src.ai.summarizer import DailySummarizer
from src.models import ContentItem
from src.processing import history
from src.processing.history import HistorySearchTool
from src.processing.tools import ToolRegistry


DAY = date(2024, 6, 12)
URL = "https://journal.test/current"


def archive(root, markdown, age=1, suffix=""):
    day = DAY - timedelta(days=age)
    path = root / f"newsradar-{day}{suffix}.md"
    path.write_text(markdown, encoding="utf-8")
    return path.name


def entry(title, url=URL, summary="Marine survey", level=3):
    return f"{'#' * level} [{title}]({url}) ⭐️ 7/10\n\n{summary}\n\nrss · Aya · Jun 11\n\n---\n\n"


def search(root, query, *, exclude="", **arguments):
    return asyncio.run(HistorySearchTool(root).execute(
        {"query": query, **arguments}, before=DAY, exclude_url=exclude,
    ))


def article(language="en", url=URL, lede="Leucaena growth"):
    return ContentItem(
        id="sample", title="Atoll", source_type="rss", url=url,
        published_at=datetime(2024, 6, 12, 18, tzinfo=timezone.utc),
        processing={
            "classification": {"profile": "science-news", "method": "ai_match"},
            "analysis": {"summary": "Initial draft", "reason": "Fieldwork", "score": 8, "tags": ["Tidepool"]},
            "artifacts": {language: {
                "language": language, "title": "Lagoon restoration",
                "blocks": [
                    {"id": "lead", "title": "Overview", "content": lede, "primary": True},
                    {"id": "detail", "title": "Setting", "content": "Andesite strata", "source_refs": ["p"]},
                ],
                "sources": [{"id": "p", "title": "Basalt mineralogy", "url": "https://rock.test/"}],
            }},
        },
    )


def publish(root, row, language="en"):
    markdown = asyncio.run(DailySummarizer().generate_summary([row], "2000-01-01", 4, language))
    return archive(root, markdown, suffix="-" + language)


@pytest.mark.parametrize("language", ["en", "zh", "ru", "fr", "ar"])
def test_current_digest_indexes_title_primary_block_and_localized_tags(tmp_path, language):
    filename = publish(tmp_path, article(language), language)
    for word in ["Lagoon", "Leucaena", "Tidepool"]:
        match, = search(tmp_path, word)
        assert match["url"] == URL
        assert "2024-06-11" in match["title"] and "Lagoon" in match["title"]
        assert filename in match["text"] and "Leucaena growth" in match["text"]
    for word in ["Andesite", "Basalt", "draft"]:
        assert not search(tmp_path, word)


@pytest.mark.parametrize("marker", ["# Rock", "- Rock", "1. Rock", "+ Rock", "8) Rock"])
def test_archive_removes_renderer_backslashes(tmp_path, marker):
    publish(tmp_path, article(lede=marker))
    match, = search(tmp_path, "Lagoon")
    assert marker in match["text"]


@pytest.mark.parametrize("level", [2, 3])
def test_chinese_phrase_in_legacy_heading(tmp_path, level):
    archive(tmp_path, entry("长江流域研究", summary="调查河口湿地修复进展", level=level))
    assert search(tmp_path, "江流")[0]["url"] == URL
    assert search(tmp_path, "湿地修复")[0]["url"] == URL
    assert not search(tmp_path, "土星环")


@pytest.mark.parametrize("title,query,negative", [
    ("Морские течения", "ТЕЧЕНИЯ", "песок"),
    ("Énergie marine", "énergie", "orage"),
    ("علوم المُحيطات", "المحيطات", "مدرسة"),
    ("カメラのセンサー", "センサ", "サクラ"),
    ("해양환경조사", "환경", "축구"),
    ("ＰＬＡＮＫＴＯＮ", "plankton", "plant"),
])
def test_unicode_search_does_not_match_unrelated_words(tmp_path, title, query, negative):
    archive(tmp_path, entry(title))
    assert search(tmp_path, query)[0]["url"] == URL
    assert search(tmp_path, negative) == []


@pytest.mark.parametrize("version", ["3.4", "3.14", "3.14.1"])
def test_specific_version_is_a_whole_token(tmp_path, version):
    archive(tmp_path, "".join(entry("Beacon " + tag, URL + tag) for tag in ["3.4", "3.14", "3.14.1"]))
    match, = search(tmp_path, version)
    assert match["url"] == URL + version


def test_title_weight_and_rare_project_name_rank_above_generic_hits(tmp_path):
    archive(tmp_path, "".join([
        entry("Summer report", URL + "/a", "Thermocline mapping"),
        entry("Ocean mapping", URL + "/b", "Mapping expedition"),
        entry("Thermocline mapping", URL + "/c", "Summer report"),
        entry("Harbor mapping", URL + "/d", "Mapping currents"),
    ]))
    selected = search(tmp_path, "Thermocline mapping")
    assert selected[0]["url"] == URL + "/c"
    assert len(selected) == 3


@pytest.mark.parametrize("age,days,available", [
    (-2, 365, False), (0, 90, False), (1, 1, True), (2, 1, False),
    (90, None, True), (91, None, False), (180, 365, True), (366, 365, False),
])
def test_digest_date_and_window_are_taken_from_filename(tmp_path, age, days, available):
    archive(tmp_path, "# 2099-01-01\n" + entry("Algae bloom"), age=age)
    (tmp_path / "newsradar-2024-02-31.md").write_text(entry("Algae", URL + "-bad"))
    (tmp_path / "other-2024-06-01.md").write_text(entry("Algae", URL + "-stray"))
    matches = search(tmp_path, "Algae", **({"days": days} if days else {}))
    assert [row["url"] for row in matches] == ([URL] if available else [])


@pytest.mark.parametrize("ending", ["#methods", "/", "?fbclid=123", "/?utm_source=ref#details"])
def test_exclude_and_collapse_urls_before_applying_limit(tmp_path, ending):
    content = entry("Coastline", URL + ending)
    content += "".join(entry("Coastline", URL + str(index)) for index in range(4))
    archive(tmp_path, content, suffix="-en")
    archive(tmp_path, content.replace("Coastline", "Coastline atlas"), suffix="-fr")
    archive(tmp_path, entry("Coastline", URL + "0" + ending), age=2)
    hits = search(tmp_path, "coastline", exclude=URL)
    unique = {row["url"].split("?")[0].split("#")[0].rstrip("/") for row in hits}
    assert len(unique) == len(hits) == 3 and URL not in unique


@pytest.mark.parametrize("tail", ["(sample)", "[tide]", "?part=(a)&stage=2"])
def test_exclusion_uses_the_same_url_encoding_as_the_renderer(tmp_path, tail):
    row = article(url=URL + tail)
    publish(tmp_path, row)
    assert len(search(tmp_path, "Lagoon")) == 1
    assert not search(tmp_path, "Lagoon", exclude=str(row.url))


@pytest.mark.parametrize("query", [None, "", " \n", 9, [], {}])
def test_query_must_be_nonblank_text(query):
    with pytest.raises(ValueError, match="query"):
        HistorySearchTool.validate_arguments({"query": query})


@pytest.mark.parametrize("days", [True, 1.0, -3, 0, 366, "12", []])
def test_window_must_be_an_integer_in_range(days):
    with pytest.raises(ValueError, match="days"):
        HistorySearchTool.validate_arguments({"query": "kelp", "days": days})


def test_source_credit_is_not_a_missing_summary(tmp_path):
    archive(tmp_path, "### [Salt flats](https://sea.test/data)\n\ngoogle\\_news · Jasper · Jun 10\n\n---\n")
    assert search(tmp_path, "Jasper") == []
    found, = search(tmp_path, "salt")
    assert "Jasper" not in found["text"]


def test_excerpt_length_and_missing_archive(tmp_path):
    assert search(tmp_path / "nonexistent", "urchin") == []
    archive(tmp_path, entry("Urchin", summary="Rock " * 250 + "ENDMARK"))
    hit, = search(tmp_path, "urchin")
    excerpt = hit["text"].split("Archived summary: ", 1)[1]
    assert excerpt.startswith("Rock") and len(excerpt) <= 500 and "ENDMARK" not in excerpt


def test_registry_uses_utc_item_date_and_url_even_with_untrusted_overrides(tmp_path):
    current = article()
    current.published_at = datetime(2024, 6, 13, 1, tzinfo=timezone(timedelta(hours=8)))
    archive(tmp_path, entry("Turtle", URL + "/same-day"), age=0)
    archive(tmp_path, entry("Turtle") + entry("Turtle", URL + "/older"), age=1)
    result = asyncio.run(ToolRegistry(tmp_path).execute(
        "r1", "history", "history_search",
        {"query": "turtle", "exclude_url": URL + "/older", "before": "2099-01-01"},
        current_item=current,
    ))
    assert (result.request_id, result.block_id, result.tool) == ("r1", "history", "history_search")
    assert [match["url"] for match in result.results] == [URL + "/older"]


def test_concurrent_requests_share_one_lazy_index(tmp_path, monkeypatch):
    archive(tmp_path, entry("Moonlit passage"))
    read = Mock(wraps=history._read_entries)
    monkeypatch.setattr(history, "_read_entries", read)

    async def run():
        cache = HistorySearchTool(tmp_path)
        read.assert_not_called()
        return await asyncio.gather(*(
            cache.execute({"query": word}, before=DAY)
            for word in ["moonlit", "passage", "marine", "survey", "desert"]
        ))

    results = asyncio.run(run())
    assert [len(batch) for batch in results] == [1, 1, 1, 1, 0]
    read.assert_called_once()
