"""Adapt NewsRadar digest markup for clients that only accept Markdown."""

import html
import re
from urllib.parse import urlsplit

from ..common.links import http_link


# The mail renderer uses this capture to decode literal Markdown punctuation.
_INLINE_MARKS = "\\`*_{}[]()<>#!|+"
MARKDOWN_BACKSLASH_RE = re.compile(r"\\([" + re.escape(_INLINE_MARKS + ".-") + "])")
_ESCAPES = str.maketrans({char: "\\" + char for char in _INLINE_MARKS})

# Limit structural changes to the generated reference panels and digest index.
_PANEL = re.compile(
    r"<details>\s*<summary>(?P<heading>.*?)</summary>(?P<body>.*?)</details>",
    re.IGNORECASE | re.DOTALL,
)
_ENTRY = re.compile(r"<li>(.*?)</li>", re.IGNORECASE | re.DOTALL)
_LINK = re.compile(
    r"""<a\s+[^>]*?\bhref\s*=\s*(?P<quote>["'])(?P<url>.*?)(?P=quote)[^>]*>.*</a>""",
    re.IGNORECASE | re.DOTALL,
)
_ANCHOR = re.compile(
    r"""<a\s+[^>]*?\bid\s*=\s*(?:"[^"]*"|'[^']*')[^>]*>\s*</a>""",
    re.IGNORECASE,
)
_INDEX = re.compile(r"^(\d+\. )\[(.*?)\]\(#item-[\w-]+\)(?= ⭐)", re.MULTILINE)
_TAG = re.compile(r"<[^>]*>")
_UNSAFE_DESTINATION = re.compile(r"[\x00-\x20\x7f\s\\<>\[\]]")
_SAFE_URL_SCHEMES = {"http", "https", "mailto"}


def _strip_html_tags(value: str) -> str:
    # Decode after removing actual markup so a literal &lt;tag&gt; survives.
    return html.unescape(_TAG.sub("", value)).strip()


def _escape_markdown_text(value: str) -> str:
    return " ".join(value.split()).translate(_ESCAPES)


def _is_safe_markdown_link_url(value: str) -> bool:
    if _UNSAFE_DESTINATION.search(value):
        return False

    depth = 0
    for char in value:
        if char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
            if depth < 0:
                return False
    if depth:
        return False

    try:
        url = urlsplit(value)
        if url.scheme not in _SAFE_URL_SCHEMES:
            return False
        if url.scheme == "mailto":
            return bool(url.path)
        return http_link(value) is not None
    except ValueError:
        return False


def _literal(fragment: str) -> str:
    return _escape_markdown_text(_strip_html_tags(fragment))


def _reference(fragment: str) -> str:
    label = _literal(fragment)
    if not label:
        return ""
    anchor = _LINK.fullmatch(fragment.strip())
    if anchor:
        url = html.unescape(anchor["url"]).strip()
        if _is_safe_markdown_link_url(url):
            return f"- [{label}]({url})"
    return f"- {label}"


def _render_panel(panel: re.Match[str]) -> str:
    title = _literal(panel["heading"]) or "References"
    entries = _ENTRY.findall(panel["body"])
    if entries:
        body = "\n".join(filter(None, map(_reference, entries)))
    else:
        body = _literal(panel["body"])
    heading = f"**{title}**"
    return f"{heading}\n\n{body}" if body else heading


def _convert_details_to_markdown(value: str) -> str:
    return _PANEL.sub(_render_panel, value)


def clean_app_summary_markdown(value: str) -> str:
    without_targets = _ANCHOR.sub("", value)
    readable_index = _INDEX.sub(r"\1\2", without_targets)
    return _convert_details_to_markdown(readable_index)
