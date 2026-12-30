"""Publication contracts shared by the Markdown, email and webhook renderers."""

import asyncio
from datetime import datetime, timezone
import re

from bs4 import BeautifulSoup
import pytest

from src.ai.localization import LABELS, block_lead
from src.ai.markdown_utils import clean_app_summary_markdown
from src.ai.summarizer import DailySummarizer, _escape_markdown
from src.models import ArtifactSource, ContentArtifact, ContentBlock, ContentItem
from src.services.email import _render_email_markdown


DAY = "2024-06-12"
FORUM = "https://talk.test/posts/42"
REFERENCE = "https://lab.test/field"
NAMES = {
    "science-news": {"default": "Field Notes", "zh": "实地观察", "ar": "العلوم"},
    "tech-blog": {"default": "Workshop", "zh": "工作坊"},
}
LANGUAGES = ["en", "zh", "ru", "fr", "ar"]


def item(key="delta", profile="science-news", *, language=None, primary=True):
    row = ContentItem(
        id=key, title=f"Survey {key}", source_type="hackernews", author="Noor",
        url=f"https://notes.test/{key}", metadata={"discussion_url": FORUM},
        published_at=datetime(2024, 6, 12, 15, 3, tzinfo=timezone.utc),
        processing={
            "classification": {"profile": profile, "method": "ai_match"},
            "analysis": {
                "score": 8.5, "reason": "New measurements",
                "summary": "Preliminary finding", "tags": ["water", "map"],
            },
        },
    )
    if language:
        row.processing.artifacts[language] = ContentArtifact(
            language=language, title="River shift",
            blocks=[
                ContentBlock(id="summary", title="Finding", content="Stronger flow", primary=primary),
                ContentBlock(id="impact", title="Impact", content="Sand moves", source_refs=["r1", "r2"]),
            ],
            sources=[
                ArtifactSource(id="r1", title="Field data", url=REFERENCE),
                ArtifactSource(id="r2", title="Second citation", url=REFERENCE),
            ],
        )
    return row


def digest(*rows, language="en", order=None):
    renderer = DailySummarizer(NAMES, profile_order=order)
    return asyncio.run(renderer.generate_summary(list(rows), DAY, 56, language))


def messages(row, language="en"):
    renderer = DailySummarizer(NAMES)
    return (
        digest(row, language=language),
        renderer.generate_webhook_overview([row], DAY, 56, language),
        renderer.generate_webhook_item(row, language, 2, 4),
    )


@pytest.mark.parametrize("order,names", [
    (None, ["实地观察", "工作坊"]),
    (["tech-blog", "science-news"], ["工作坊", "实地观察"]),
])
def test_interleaved_items_are_numbered_within_localized_sections(order, names):
    rows = [item("delta"), item("pump", "tech-blog"), item("bay")]
    md = digest(*rows, language="zh", order=order)
    assert re.findall(r"^## (.+)$", md, re.M) == names
    assert len(re.findall(r"^# ", md, re.M)) == 1
    assert len(re.findall(r"^### ", md, re.M)) == 3
    links = re.findall(r"^(\d+)\. \[(.*?)\]\(#(.*?)\)", md, re.M)
    assert set(links) == {
        ("1", "Survey delta", "item-science-news-1"),
        ("2", "Survey bay", "item-science-news-2"),
        ("1", "Survey pump", "item-tech-blog-1"),
    }
    anchors = re.findall(r'<a id="([^"]+)"></a>', md)
    assert [link[2] for link in links] == anchors
    view = DailySummarizer(NAMES, order).build_view(rows, "zh")
    assert [group.name for group in view.groups] == names
    assert view.item_count == 3
    entries = [entry for group in view.groups for entry in group.items]
    assert [entry.global_index for entry in entries] == [1, 2, 3]
    assert [entry.anchor_id for entry in entries] == anchors
    for group in view.groups:
        assert [entry.index for entry in group.items] == list(range(1, len(group.items) + 1))
        assert all(entry.group_count == len(group.items) for entry in group.items)


@pytest.mark.parametrize("primary", [True, False])
def test_primary_and_supplementary_blocks_have_different_positions(primary):
    row = item(language="en", primary=primary)
    md, overview, single = messages(row)
    for output in (md, single):
        assert "Preliminary finding" not in output
        assert output.index("River shift") < output.index("Stronger flow")
        assert output.index("hackernews") < output.index("**「Impact」** Sand moves")
        if primary:
            assert "Finding" not in output
            assert output.index("Stronger flow") < output.index("hackernews")
        else:
            assert output.index("hackernews") < output.index("**「Finding」** Stronger flow")
        assert output.count(REFERENCE) == 1 and "Field data" in output
        assert output.index("Sand moves") < output.index(REFERENCE)
    assert "River shift" in overview and str(row.url) in overview and "8.5/10" in overview
    for detail in ["Stronger flow", "Sand moves", FORUM, REFERENCE, "<details>", "Tags"]:
        assert detail not in overview
    assert single.startswith("Item 2/4") and "\n## [River shift]" in single
    assert "NewsRadar Daily" not in single


def test_manual_webhook_title_and_score():
    row = item(language="en")
    detail = DailySummarizer().generate_webhook_item(row, "en", 1, 2, title="Preview", score=0)
    assert "Preview" in detail and "0/10" in detail and "River shift" not in detail


@pytest.mark.parametrize("language,header,selection,empty,position,stamp", [
    ("en", "NewsRadar Daily", "From 56 items", "Analyzed 56", "Item 2/4", "Jun 12, 15:03"),
    ("zh", "每日速递", "从 56 条内容中筛选出 1", "已分析 56", "第 2/4 条", "6月12日 15:03"),
    ("fr", "Briefing quotidien", "1 sur 56", "56 éléments analysés", "Élément 2/4", "12/06/2024 15:03"),
    ("ru", "Ежедневный дайджест", "1 из 56", "материалов (56)", "Материал 2/4", "12.06.2024 15:03"),
    ("ar", "نشرة NewsRadar", "1 من أصل 56", "المحلَّلة: 56", "المادة 2 من 4", "12/06/2024 15:03"),
])
def test_localized_summary_empty_day_and_webhook_headers(language, header, selection, empty, position, stamp):
    summary, overview, card = messages(item(language=language), language)
    quiet = digest(language=language)
    for document in [summary, overview, quiet]:
        assert header in document.splitlines()[0] and DAY in document.splitlines()[0]
    assert selection in summary and empty in quiet
    assert position in card and stamp in card and stamp in summary
    assert "56" in overview and "River shift" in overview
    assert "Stronger flow" not in overview
    assert "Stronger flow" in card and "Stronger flow" in summary
    assert "item-science-news-" not in quiet


@pytest.mark.parametrize("language,discussion,references,tags", [
    ("en", "Discussion", "References", "Tags"),
    ("zh", "社区讨论", "参考链接", "标签"),
    ("ru", "Обсуждение", "Ссылки", "Теги"),
    ("fr", "Discussion", "Références", "Étiquettes"),
    ("ar", "النقاش", "المراجع", "الوسوم"),
])
def test_language_resources_cover_every_output_context(language, discussion, references, tags):
    assert LABELS[language].keys() == LABELS["en"].keys()
    assert all(value.strip() for value in LABELS[language].values())
    summary, _, card = messages(item(language=language), language)
    for text in [summary, card]:
        assert f"[{discussion}]({FORUM})" in text
        assert f"<summary>{references}</summary>" in text
        assert f"**{tags}**" in text


@pytest.mark.parametrize("language", LANGUAGES)
def test_discussion_is_omitted_when_it_points_back_to_the_article(language):
    row = item()
    row.metadata["discussion_url"] = str(row.url)
    summary, _, card = messages(row, language)
    assert summary.count(str(row.url)) == card.count(str(row.url)) == 1


@pytest.mark.parametrize("language", ["en", "zh", "fr", "ru"])
@pytest.mark.parametrize("title", ["Signal", "Signal?", "Signal:"])
def test_corner_marks_and_no_direction_controls_in_ltr_languages(language, title):
    assert block_lead(title, language) == f"**「{title}」**"
    for output in messages(item(language=language), language):
        assert not re.search("[\u2066-\u2069]", output)


@pytest.mark.parametrize("title,lead", [
    ("التفسير", "**التفسير:**"), ("السبب:", "**السبب:**"), ("لماذا؟", "**لماذا؟**"),
    ("خطر!", "**خطر!**"), ("أثر.", "**أثر.**"), ("Why?", "**\u2066Why?\u2069**"),
])
def test_arabic_block_punctuation(title, lead):
    assert block_lead(title, "ar") == lead


def test_direction_of_untranslated_text_fallback_profile_name_and_individual_tags():
    row = item(profile="tech-blog")
    md = digest(row, language="ar")
    for field in ["Workshop", "Survey delta", "Noor", "Preliminary finding"]:
        assert f"\u2066{field}\u2069" in md
    assert "\u2068`#water`\u2069، \u2068`#map`\u2069" in md
    translated = digest(item(language="ar"), language="ar")
    assert "## العلوم" in translated
    assert "**\u2066Impact\u2069:** \u2066Sand moves\u2069" in translated


def test_existing_chinese_artifact_is_converted_in_all_views():
    row = item(language="zh")
    zh = row.processing.artifacts["zh"]
    zh.title = "觀測臺發佈報告"
    zh.blocks[0].content = "資料顯示環境變化"
    zh.blocks[1].title = "後續"
    md, overview, card = messages(row, "zh")
    assert all("观测台发布报告" in output for output in (md, overview, card))
    for output in (md, card):
        assert "资料显示环境变化" in output and "「后续」" in output


@pytest.mark.parametrize("raw,escaped", [
    ("# Chapter", r"\# Chapter"), ("  ## Section", r"  \#\# Section"),
    ("- dash", r"\- dash"), ("+ plus", r"\+ plus"), ("* star", r"\* star"),
    ("27. name", r"27\. name"), ("5) text", r"5\) text"), ("> quoted", "&gt; quoted"),
])
def test_untrusted_line_prefixes_do_not_start_markdown_blocks(raw, escaped):
    assert _escape_markdown("Intro\n" + raw) == "Intro\n" + escaped


@pytest.mark.parametrize("quoted", ['"A"', "'B'", "“湾区”", "L'eau"])
def test_text_quotes_remain_readable_and_html_remains_literal(quoted):
    assert _escape_markdown(quoted + " <b>&") == quoted + " &lt;b&gt;&amp;"
    row = item()
    row.title = quoted
    for output in messages(row):
        assert quoted in output


def test_unsafe_title_author_and_blocks_are_rendered_as_data():
    row = item(language="en")
    row.author = "[bad] <admin>"
    artifact = row.processing.artifacts["en"]
    artifact.title = "Targets [open](x) <img>"
    artifact.blocks[0].content = "River\n# Forged\n<script>act()</script>"
    artifact.blocks[1].title = "**label**"
    artifact.sources[0].title = 'A "quote" & <b>'
    summary, overview, detail = messages(row)
    for output in (summary, overview, detail):
        assert r"Targets \[open\]\(x\) &lt;img&gt;" in output
        assert "<img>" not in output
    for output in (summary, detail):
        assert r"\[bad\] &lt;admin&gt;" in output
        assert r"\# Forged" in output and "<script>" not in output
        assert r"\*\*label\*\*" in output
        assert "A &quot;quote&quot; &amp; &lt;b&gt;" in output


@pytest.mark.parametrize("url", ["javascript:run()", "data:text/html,boom", "file:///read", "https://lab.test/\nbad"])
def test_unsafe_reference_and_discussion_targets_are_omitted(url):
    row = item(language="en")
    row.metadata["discussion_url"] = url
    for source in row.processing.artifacts["en"].sources:
        source.url = url
    for output in messages(row):
        assert url not in output and "[Discussion]" not in output
        assert "<li><a" not in output


@pytest.mark.parametrize("scheme", ["http", "https"])
def test_reference_attributes_and_markdown_targets_escape_separately(scheme):
    row = item(language="en")
    row.metadata["discussion_url"] = f"{scheme}://talk.test/a(b)?x=1&y=2"
    row.processing.artifacts["en"].sources[0].url = f'{scheme}://lab.test/" onclick="test'
    md = digest(row)
    assert f"({scheme}://talk.test/a%28b%29?x=1&amp;y=2)" in md
    assert ' onclick="' not in md
    links = BeautifulSoup(md, "html.parser").select("details a")
    assert all(set(link.attrs) == {"href"} for link in links)
    assert any(link["href"].startswith(f"{scheme}://lab.test/") for link in links)


@pytest.mark.parametrize("char", ["\x00", "\x08", "\x0b", "\x1f", "\ufffe", "\uffff"])
def test_xml_excluded_characters_are_absent_from_feeds(char):
    row = item()
    row.title = "Left" + char + "Right"
    row.processing.analysis.summary = "Summary" + char + "end"
    row.processing.analysis.tags = ["tag" + char + "name"]
    md = digest(row)
    assert char not in md and "Left" in md and "Right" in md


@pytest.mark.parametrize("tag,display", [
    ("model_v2", "model_v2"), ("a**b**", "a**b**"), ("rock&sand", "rock&sand"),
    ("a|b", "a|b"), ("a`b", "ab"), ("[rock](land)", "rock(land)"),
    ("<page>", "‹page›"), ("&amp;lt;x&amp;gt;", "‹x›"), ("&amp;#60;x&amp;#62;", "‹x›"),
    ("a&amp;amp;b", "a&b"), ("q\u200b\u202e\u2067r", "qr"), ("high\ntide", "high tide"),
])
def test_tag_code_spans_survive_markdown_to_email(tag, display):
    row = item()
    row.processing.analysis.tags = [tag, "ok"]
    md = digest(row)
    assert f"`#{display}`, `#ok`" in md
    mail = BeautifulSoup(_render_email_markdown(md), "html.parser")
    assert [node.get_text() for node in mail.find_all("code")] == ["#" + display, "#ok"]


@pytest.mark.parametrize("tags", [[], ["", "  "], ["\u200b", "\u202e"], ["[]", "`"]])
def test_no_empty_tags_label(tags):
    row = item()
    row.processing.analysis.tags = tags
    assert "**Tags**" not in digest(row)


def test_app_cleanup_preserves_article_links_and_converts_reference_lists():
    row = item(language="en")
    md = digest(row) + "\n1. [See appendix](#appendix)\n\n[Field guide](https://book.test/guide)\n"
    cleaned = clean_app_summary_markdown(md)
    assert "#item-science-news-" not in cleaned and "<a id=" not in cleaned
    assert "<details>" not in cleaned and "<li>" not in cleaned
    assert "1. River shift" in cleaned and f"### [River shift]({row.url})" in cleaned
    assert f"[Field data]({REFERENCE})" in cleaned and "**References**" in cleaned
    assert "[See appendix](#appendix)" in cleaned and "[Field guide](https://book.test/guide)" in cleaned
