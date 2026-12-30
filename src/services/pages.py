"""Render the optional Jekyll copy without changing the archived Markdown."""

import html
import re
from pathlib import Path

from ..ai.localization import is_rtl
from ..common.files import atomic_write_text
from ..storage.manager import safe_output_path

_JEKYLL_ENDRAW_RE = re.compile(r"{%(-?\s*endraw\s*-?%})", flags=re.IGNORECASE)


def _escape_jekyll_liquid(content: str) -> str:
    if not content:
        return ""
    # Close our raw block and print the opening delimiter as a Liquid string.
    # Only the validated tail of an endraw tag may appear outside the block.
    literal = _JEKYLL_ENDRAW_RE.sub(r"{% endraw %}{{ '{%' }}\1{% raw %}", content)
    return "{% raw %}\n" + literal + "\n{% endraw %}\n"


def _pages_post_body(content: str, language: str) -> str:
    markdown = _escape_jekyll_liquid(content)
    if not is_rtl(language):
        return markdown
    tag = html.escape(language, quote=True)
    return f'<div dir="rtl" lang="{tag}" markdown="1">\n\n{markdown}\n</div>\n'


def save_pages_post(summary: str, date: str, lang: str) -> Path:
    directory = Path("docs") / "_posts"
    destination = safe_output_path(directory, f"{date}-summary-{lang}.md")
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", date) or not re.fullmatch(
        r"[a-zA-Z0-9_-]+", lang
    ):
        raise ValueError("Expected an ISO date and a language tag for the post")

    header = "\n".join((
        "---",
        "layout: default",
        f'title: "NewsRadar Summary: {date} ({lang.upper()})"',
        f"date: {date}",
        f'lang: "{lang}"',
        "---",
        "",
        "",
    ))
    first, newline, rest = summary.partition("\n")
    content = rest.strip() if newline and first.startswith("# ") else summary
    directory.mkdir(parents=True, exist_ok=True)
    atomic_write_text(destination, header + _pages_post_body(content, lang))
    return destination
