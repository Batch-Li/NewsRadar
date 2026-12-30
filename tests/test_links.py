import pytest

from src.ai.markdown_utils import clean_app_summary_markdown
from src.common.links import encode_digest_url, http_link


@pytest.mark.parametrize("value", [
    None, True, 4, [], "", "  ", "relative/article", "//paper.test", "https:",
    "mailto:desk@test", "file:///tmp/example", "https://:9010/post",
    "https://[invalid", "http://news.test:no", "https://news.test:90000",
    "https://paper.test/x\ny", "https://paper.test/a\tb", "http://host/a\x00b",
    "https://host/a\x7fb",
])
def test_unusable_link_has_no_target(value):
    assert http_link(value) is None


@pytest.mark.parametrize("link", [
    "HTTP://Internal:8080/post/3", "https://[2001:db8::1]:9000/a",
    "https://杂志.test/星空#图一", "https://paper.test/file?q=a%2fb+z&n=4",
])
def test_link_validation_preserves_spelling(link):
    assert http_link(f" \t{link}\n ") == link


@pytest.mark.parametrize(("raw", "expected"), [
    ("https://host/sky (2)/雪", "https://host/sky%20%282%29/%E9%9B%AA"),
    ("https://host/a%2fb?q=7%20x&lang=en+#a[b]", "https://host/a%2fb?q=7%20x&lang=en+#a%5Bb%5D"),
    ("https://[2001:db8::7]:8443/[a]?q[]=1", "https://[2001:db8::7]:8443/%5Ba%5D?q%5B%5D=1"),
    ("http://host/a<b>\\c", "http://host/a%3Cb%3E%5Cc"),
])
def test_markdown_encoding_is_idempotent(raw, expected):
    assert encode_digest_url(raw) == expected
    assert encode_digest_url(expected) == expected


def test_cleanup_accepts_encoded_array_parameter():
    target = encode_digest_url("https://archive.test/editions?issue[]=27&lang=zh")
    line = f"See [7]({target})"
    assert clean_app_summary_markdown(line) == line
