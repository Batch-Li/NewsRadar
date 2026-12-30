import pytest

from src.common.html import feed_field, feed_text, html_to_text


@pytest.mark.parametrize(("markup", "text"), [
    ("", ""),
    ("东<span>北</span><b>方</b>向", "东北方向"),
    ("<div>One<p>Two</p>Three</div>", "One\n\nTwo\n\nThree"),
    ("<p>Heat<br>map</p>\n<p>Scale</p>", "Heat\nmap\n\nScale"),
    ("<ol><li>甲</li><li>乙</li></ol>", "甲\n\n乙"),
    ("<p>&lt;tag&gt;&nbsp;&amp; &#9733;</p>", "<tag> & ★"),
    ("<pre>6\n   9</pre>", "6\n   9"),
    ("x<style>body{}</style><!-- note --><script>hide()</script>y", "xy"),
])
def test_readable_markup(markup, text):
    assert html_to_text(markup) == text


@pytest.mark.parametrize(("kind", "render"), [
    ("html", True), ("XHTML", True), ("text/html; charset=UTF-8", True),
    ("application/xhtml+xml", True), ("text/plain", False),
    ("text/markdown", False), (None, False),
])
def test_copied_summary_inherits_matching_media_type(kind, render):
    value = "Look <em>up</em> &amp; east"
    expected = "Look up & east" if render else value
    entry = {"summary": value, "content": [{"type": kind, "value": value}]}
    assert feed_text(value, kind) == expected
    assert feed_field(entry, "summary") == expected


def test_explicit_type_wins_and_unrelated_content_is_ignored():
    entry = {
        "title": "<b>Map</b>", "title_detail": {"type": "text/plain"},
        "summary": "<i>Coordinates</i>",
        "content": [{"type": "text/html", "value": "<b>Map</b>"}],
    }
    assert feed_field(entry, "title") == entry["title"]
    assert feed_field(entry, "summary") == entry["summary"]
    assert feed_field(entry, "missing") == ""
    assert feed_text(["bad"], "text/html") == ""
