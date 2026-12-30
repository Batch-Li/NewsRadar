"""Build WeCom group-robot messages without performing HTTP requests."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit

from ..ai.localization import get_labels
from ..ai.summarizer import DailySummarizer
from ..models import ContentItem

WECOM_MARKDOWN_BYTE_LIMIT = 4096
WECOM_CARD_MAX_HEADLINES = 3
DEFAULT_MARKDOWN_BODY: dict[str, Any] = {
    "msgtype": "markdown",
    "markdown": {"content": "#{message_title}\n\n#{summary}"},
}


def _payload(body: str | None) -> dict[str, Any]:
    if not body:
        return {}
    try:
        parsed = json.loads(body)
    except (ValueError, RecursionError):
        return {}
    return parsed if isinstance(parsed, dict) else {}


def needs_card(body: str | None) -> bool:
    """The limit applies to the decoded markdown field, including the title."""
    data = _payload(body)
    markdown = data.get("markdown")
    if data.get("msgtype") != "markdown" or not isinstance(markdown, dict):
        return False
    text = markdown.get("content")
    return isinstance(text, str) and len(text.encode("utf-8")) > WECOM_MARKDOWN_BYTE_LIMIT


def upload_media_url(webhook_url: str, media_type: str = "file") -> str | None:
    try:
        address = urlsplit(webhook_url)
    except ValueError:
        return None
    root, match, tail = address.path.partition("/webhook/send")
    if not match or address.scheme not in ("http", "https") or not address.hostname:
        return None
    params = parse_qsl(address.query, keep_blank_values=True)
    query = [(key, value) for key, value in params if key != "type"]
    query.append(("type", media_type))
    return address._replace(
        path=f"{root}/webhook/upload_media{tail}", query=urlencode(query), fragment=""
    ).geturl()


def uploaded_media_id(body: str) -> str | None:
    data = _payload(body)
    identifier = data.get("media_id")
    if data.get("errcode", 0) != 0 or not isinstance(identifier, str):
        return None
    return identifier if identifier.strip() else None


def digest_filename(variables: dict[str, Any]) -> str:
    parts = ["NewsRadar", str(variables.get("date") or "digest")]
    if variables.get("language"):
        parts.append(str(variables["language"]))
    # Keep attachment names local to a single path component.
    return re.sub(r'[\\/"\x00-\x1f\x7f]', "_", "-".join(parts)) + ".md"


def _render_placeholders(template: str, variables: dict[str, Any]) -> str:
    def value(match: re.Match[str]) -> str:
        replacement = variables.get(match[1])
        return match[0] if replacement is None else str(replacement)

    return re.sub(r"#\{(\w+)\}", value, template)


def safe_headline_url(value: object) -> str | None:
    link = str(value or "").strip()
    if not link or re.search(r"[\x00-\x1f\x7f\\]", link):
        return None
    try:
        parsed = urlsplit(link)
        if parsed.scheme not in ("http", "https") or not parsed.hostname:
            return None
        if parsed.username is not None or parsed.port == 0:
            return None
    except ValueError:
        return None
    return link


def published_digest_url(template: str | None, variables: dict[str, Any]) -> str | None:
    if not template:
        return None
    fields = variables.copy()
    parts = str(fields.get("date", "")).split("-")
    if len(parts) == 3:
        fields.update(zip(("year", "month", "day"), parts))
    link = _render_placeholders(template, fields)
    return None if "#{" in link else safe_headline_url(link)


@dataclass(frozen=True)
class DigestCard:
    """An attachment card is ready for preview before the media ID exists."""

    title: str
    desc: str
    headlines: list[dict[str, str]]
    digest_label: str
    read_digest_text: str
    published_url: str | None
    filename: str | None

    def render(self, media_id: str = "<uploaded media_id>") -> str | None:
        target = self.published_url
        if not target and self.headlines:
            target = self.headlines[0].get("url")
        if not target:
            return None

        rows: list[dict[str, Any]] = [
            dict(type=0, keyname=f"#{rank}", value=item["title"])
            for rank, item in enumerate(self.headlines, start=1)
        ]
        if self.published_url:
            link = dict(type=1, value=self.read_digest_text, url=self.published_url)
        else:
            link = dict(type=2, value=self.filename, media_id=media_id)
        rows.append({"keyname": self.digest_label, **link})
        card = {
            "card_type": "text_notice",
            "main_title": dict(title=self.title, desc=self.desc),
            "horizontal_content_list": rows,
            "card_action": dict(type=1, url=target),
        }
        return json.dumps(dict(msgtype="template_card", template_card=card), ensure_ascii=False)

    def upload_options(self, summary: str, headers: dict[str, str]) -> dict[str, Any]:
        # httpx generates the multipart boundary and its matching Content-Type.
        media = self.filename, summary.encode("utf-8"), "text/markdown; charset=utf-8"
        return {
            "headers": {k: v for k, v in headers.items() if k.lower() != "content-type"},
            "files": {"media": media},
        }


def build_digest_card(
    variables: dict[str, Any],
    items: list[ContentItem],
    summarizer: DailySummarizer,
    published_template: str | None,
) -> DigestCard:
    language = variables["language"]
    labels = get_labels(language)
    view = summarizer.build_view(items, language)
    articles = (entry for group in view.groups for entry in group.items)
    headlines = []
    for article in articles:
        link = safe_headline_url(article.item.url)
        if link:
            headlines.append(dict(title=article.title, url=link))
            if len(headlines) == WECOM_CARD_MAX_HEADLINES:
                break
    hosted = published_digest_url(published_template, variables)
    return DigestCard(
        title=variables["message_title"],
        desc=labels["overview_selected"].format(
            selected=variables["important_items"], total=variables["all_items"]
        ),
        headlines=headlines,
        digest_label=labels["card_digest_label"],
        read_digest_text=labels["card_read_text"],
        published_url=hosted,
        filename=None if hosted else digest_filename(variables),
    )
