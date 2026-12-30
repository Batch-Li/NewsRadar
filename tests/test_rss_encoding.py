import pytest


@pytest.mark.parametrize(("encoding", "declare_xml", "http_charset", "headline"), [
    ("gbk", "gb2312", None, "太空观测"),
    ("shift_jis", "Shift_JIS", None, "星の写真"),
    ("cp1252", None, "windows-1252", "Éclipse – 22 h"),
    ("iso-8859-1", "iso-8859-1", None, "Août à Paris"),
    ("utf-8-sig", None, None, "밤하늘의 별"),
])
def test_xml_and_http_charset_apply_to_title_and_body(
    read_rss, rss_document, encoding, declare_xml, http_charset, headline,
):
    xml = rss_document(
        f"<title>{headline}</title><link>/news</link>"
        f"<description>{headline} (1)</description>"
    )
    if declare_xml:
        xml = f'<?xml version="1.0" encoding="{declare_xml}"?>' + xml
    mime = "application/rss+xml"
    if http_charset:
        mime += f"; charset={http_charset}"
    report = read_rss(xml.encode(encoding), headers={"Content-Type": mime})
    assert report.status == "success", report.failures
    story, = report.items
    assert story.title == headline
    assert story.content == headline + " (1)"
