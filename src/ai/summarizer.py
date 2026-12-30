"""Build the shared digest index and render it for archives and messaging."""

import html
import re
import unicodedata
from collections.abc import Iterator
from dataclasses import dataclass
from itertools import groupby
from operator import attrgetter

from ..common.links import encode_digest_url, http_link
from ..models import ContentAnalysis, ContentArtifact, ContentItem
from .localization import (
    LABELS as LABELS,
    block_lead,
    get_labels,
    isolate,
    isolate_ltr,
    normalize_language,
)
from .markdown_utils import MARKDOWN_BACKSLASH_RE


_SEPARATOR = "\n\n---\n\n"
_INVALID_XML = re.compile(r"[^\x09\x0a\x0d\x20-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]")
_MD_ESCAPES = str.maketrans({c: "\\" + c for c in "\\`*_{}[]()#!|"})
_LIST_PREFIX = re.compile(r"^( {0,3})(?:([-+])|(\d+)\.)(?= )", re.MULTILINE)
_TAG_FILTER = str.maketrans(
    "<>", "‹›",
    "[]`\xad\u061c\u200b\u200e\u200f\u2060\ufeff"
    "\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069",
)
_HAN = r"[\u3400-\u4dbf\u4e00-\u9fff]"
_LATIN = r"[A-Za-z0-9]"
_SPACING = re.compile(rf"(?<={_HAN})(?={_LATIN})|(?<={_LATIN})(?={_HAN})")


def _xml_text(value: object) -> str:
    """Retain word boundaries when filtering XML 1.0 control characters."""
    return _INVALID_XML.sub(lambda m: " " if m[0].isspace() else "", str(value))


def _escape_markdown(value: object) -> str:
    text = html.escape(_xml_text(value), quote=False).translate(_MD_ESCAPES)

    def escape_list(match: re.Match[str]) -> str:
        indent, bullet, number = match.groups()
        return indent + ("\\" + bullet if bullet else number + r"\.")

    return _LIST_PREFIX.sub(escape_list, text)


def _markdown_text(value: object, language: str) -> str:
    return isolate_ltr(_escape_markdown(value), language)


def _code_span(value: object) -> str:
    """Reduce nested entities and escapes to the literal text shown in a tag."""
    current = _xml_text(value)
    while True:
        decoded = MARKDOWN_BACKSLASH_RE.sub(r"\1", html.unescape(current))
        decoded = " ".join(decoded.translate(_TAG_FILTER).split())
        decoded = "".join(c for c in decoded if unicodedata.category(c) != "Cc")
        if current == decoded:
            return decoded
        current = decoded


def _safe_url(value: object) -> str | None:
    url = http_link(value)
    if url is None:
        return None
    try:
        return html.escape(encode_digest_url(url), quote=True)
    except ValueError:
        return None


def _pangu(text: str) -> str:
    return _SPACING.sub(" ", text)


def _link(label: str, destination: str | None) -> str:
    return f"[{label}]({destination})" if destination else label


@dataclass(frozen=True)
class SummaryItemView:
    item: ContentItem
    index: int
    global_index: int
    group_count: int
    title: str
    score: float | str
    anchor_id: str


@dataclass(frozen=True)
class SummaryGroupView:
    profile_id: str
    name: str
    items: list[SummaryItemView]


@dataclass(frozen=True)
class DailySummaryView:
    groups: list[SummaryGroupView]
    item_count: int


@dataclass(frozen=True)
class _Story:
    """Resolve a single language without mixing sections from other editions."""

    title: str
    score: float | str
    artifact: ContentArtifact | None
    analysis: ContentAnalysis | None

    @classmethod
    def select(cls, item: ContentItem, language: str) -> "_Story":
        result = item.processing
        artifact = result.artifacts.get(language) if result else None
        analysis = result.analysis if result else None
        return cls(
            title=artifact.title if artifact else item.title,
            score=analysis.score if analysis and analysis.score is not None else "?",
            artifact=artifact,
            analysis=analysis,
        )

    def introduction(self) -> str:
        if self.artifact:
            return next((b.content for b in self.artifact.blocks if b.primary), "")
        return self.analysis.summary if self.analysis else ""


@dataclass(frozen=True)
class _Edition:
    language: str
    labels: dict[str, str]

    def prose(self, text: str) -> str:
        return _pangu(text) if self.language == "zh" else text

    def text(self, text: str) -> str:
        return _markdown_text(self.prose(text), self.language)

    def headline(self, title: str, url: str | None, score: float | str) -> str:
        return f"{_link(self.text(title), url)} ⭐️ {score}/10"

    def index(self, view: DailySummaryView, *, external: bool) -> str:
        sections = []
        for group in view.groups:
            lines = [f"**{self.text(group.name)}**"]
            for row in group.items:
                url = _safe_url(row.item.url) if external else "#" + row.anchor_id
                lines.append(f"{row.index}. {self.headline(row.title, url, row.score)}")
            sections.append("\n".join(lines))
        return "\n\n".join(sections)

    def byline(self, item: ContentItem, article_url: str | None) -> str:
        meta = item.metadata
        rank = meta.get("trend_rank")
        credits = []
        if meta.get("subreddit"):
            credits.append(f"r/{meta['subreddit']}")
        if rank and meta.get("source_name"):
            credits.append(f"{meta['source_name']} #{rank}")
            credits.extend(filter(None, (item.author, meta.get("trend_metric"))))
        else:
            credits.append(meta.get("feed_name") or item.author or "unknown")

        # Readers identify a source line by its initial source type.
        fields = [_escape_markdown(item.source_type.value)]
        fields.extend(_markdown_text(credit, self.language) for credit in credits)
        stamp = self.labels["published_at"].format(dt=item.published_at)
        if rank and item.published_at.utcoffset() is not None:
            stamp += f" UTC{item.published_at:%z}"
        fields.append(stamp)
        discussion = _safe_url(meta.get("discussion_url"))
        if discussion and discussion != article_url:
            fields.append(_link(self.labels["discussion"], discussion))
        return " · ".join(fields)

    def references(self, artifact: ContentArtifact) -> str:
        seen = set()
        rows = [f"<details><summary>{self.labels['references']}</summary>", "<ul>"]
        for source in artifact.sources:
            href = _safe_url(source.url)
            name = html.escape(isolate_ltr(_xml_text(source.title), self.language))
            if href:
                if href in seen:
                    continue
                seen.add(href)
                name = f'<a href="{href}">{name}</a>'
            rows.append(f"<li>{name}</li>")
        rows.extend(("", "</ul>", "</details>"))
        return "\n".join(rows)

    def tags(self, analysis: ContentAnalysis) -> str:
        codes = (
            isolate(f"`#{name}`", self.language)
            for name in map(_code_span, analysis.tags)
            if name
        )
        line = self.labels["tag_separator"].join(codes)
        return f"**{self.labels['tags']}**: {line}" if line else ""

    def paragraphs(self, story: _Story, item: ContentItem, url: str | None) -> Iterator[str]:
        if intro := story.introduction():
            yield self.text(intro)
        yield self.byline(item, url)
        if story.artifact:
            for block in story.artifact.blocks:
                if not block.primary:
                    heading = _escape_markdown(self.prose(block.title))
                    yield f"{block_lead(heading, self.language)} {self.text(block.content)}"
            if story.artifact.sources:
                yield self.references(story.artifact)
        if story.analysis and (tags := self.tags(story.analysis)):
            yield tags


def _chart_lines(item: ContentItem) -> Iterator[str]:
    meta = item.metadata
    title = _link(_escape_markdown(item.title), _safe_url(item.url))
    fields = [f"- **{_escape_markdown(meta['trend_rank'])}**", title]
    for field in (item.author, meta.get("trend_metric")):
        if field:
            fields.append(_escape_markdown(field))
    yield " · ".join(fields)
    if item.comments:
        discussion = _safe_url(meta.get("discussion_url"))
        yield "  - " + _link("评论摘选", discussion)
        for comment in item.comments:
            text = " ".join(comment.text.split())
            if len(text) > 120:
                text = text[:120] + "…"
            votes = f" · {comment.score} 赞" if comment.score is not None else ""
            yield "    - " + _escape_markdown(text) + votes


class DailySummarizer:
    def __init__(
        self,
        profile_names: dict[str, dict[str, str]] | None = None,
        profile_order: list[str] | None = None,
    ):
        self.profile_names = profile_names or {}
        self.profile_order = profile_order or []

    @staticmethod
    def _profile_id(item: ContentItem) -> str:
        profile = item.processing.classification.profile if item.processing else item.profile
        return profile if isinstance(profile, str) else "unclassified"

    def profile_name(self, profile_id: str, language: str) -> str:
        names = self.profile_names.get(profile_id, {})
        fallback = profile_id.replace("_", " ").replace("-", " ").title()
        return names.get(language, names.get("default", fallback))

    def build_view(self, items: list[ContentItem], language: str) -> DailySummaryView:
        grouped: dict[str, list[ContentItem]] = {key: [] for key in self.profile_order}
        for item in items:
            grouped.setdefault(self._profile_id(item), []).append(item)

        groups = []
        count = 0
        for identifier, members in grouped.items():
            if not members:
                continue
            rows = []
            for position, item in enumerate(members, start=1):
                story = _Story.select(item, language)
                count += 1
                rows.append(SummaryItemView(
                    item=item,
                    index=position,
                    global_index=count,
                    group_count=len(members),
                    title=normalize_language(story.title, language),
                    score=story.score,
                    anchor_id=self._item_anchor(identifier, position),
                ))
            name = normalize_language(self.profile_name(identifier, language), language)
            groups.append(SummaryGroupView(identifier, name, rows))
        return DailySummaryView(groups, count)

    @staticmethod
    def _item_anchor(profile_id: str, index: int) -> str:
        slug = re.sub(r"[^A-Za-z0-9_-]+", "-", profile_id).strip("-")
        return f"item-{slug or 'unclassified'}-{index}"

    @staticmethod
    def generate_trend_preview(items: list[ContentItem]) -> str:
        lines = ["# 社交平台热榜", "", "榜单时间均为北京时间。热度仅供同一平台内比较。"]
        for _, platform in groupby(items, key=attrgetter("source_type")):
            first = next(platform)
            heading = _escape_markdown(first.metadata["source_name"])
            lines.extend(("", f"## {heading} · {first.published_at:%Y-%m-%d %H:%M}", ""))
            lines.extend(_chart_lines(first))
            for entry in platform:
                lines.extend(_chart_lines(entry))
        return "\n".join(lines)

    def _digest(
        self, items: list[ContentItem], date: str, total: int, language: str, *, overview: bool
    ) -> str:
        labels = get_labels(language)
        if not items:
            return self._generate_empty_summary(date, total, labels)
        edition = _Edition(language, labels)
        view = self.build_view(items, language)
        selection = labels["overview_selected" if overview else "selected_items"]
        header = f"# {labels['header']} - {date}\n\n> " + selection.format(
            selected=view.item_count, total=total
        )
        listing = edition.index(view, external=overview)
        if overview:
            document = "\n\n".join((header, labels["overview_details"], listing))
        else:
            parts = [header, _SEPARATOR, listing, _SEPARATOR]
            for group in view.groups:
                parts.append(f"## {edition.text(group.name)}\n\n")
                for row in group.items:
                    parts.append(self._format_item(
                        row.item, labels, language, row.index, heading_level=3,
                        anchor_id=row.anchor_id, title_override=row.title, score_override=row.score,
                    ))
            document = "".join(parts)
        return normalize_language(document, language)

    async def generate_summary(
        self, items: list[ContentItem], date: str, total_fetched: int, language: str = "en"
    ) -> str:
        return self._digest(items, date, total_fetched, language, overview=False)

    def generate_webhook_overview(
        self, items: list[ContentItem], date: str, total_fetched: int, language: str = "en"
    ) -> str:
        return self._digest(items, date, total_fetched, language, overview=True)

    def generate_webhook_item(
        self,
        item: ContentItem,
        language: str,
        index: int,
        total: int,
        *,
        title: str | None = None,
        score: float | str | None = None,
    ) -> str:
        labels = get_labels(language)
        position = labels["item_position"].format(index=index, total=total)
        body = self._format_item(
            item, labels, language, index, title_override=title, score_override=score
        ).removesuffix(_SEPARATOR)
        return normalize_language(f"{position}\n\n{body}", language)

    def _format_item(
        self,
        item: ContentItem,
        labels: dict,
        language: str,
        index: int,
        *,
        heading_level: int = 2,
        anchor_id: str | None = None,
        title_override: str | None = None,
        score_override: float | str | None = None,
    ) -> str:
        edition = _Edition(language, labels)
        story = _Story.select(item, language)
        target = html.escape(anchor_id or f"item-{index}")
        url = _safe_url(item.url)
        score = story.score if score_override is None else score_override
        heading = edition.headline(title_override or story.title, url, score)
        first = f'<a id="{target}"></a>\n{"#" * heading_level} {heading}'
        return "\n\n".join((first, *edition.paragraphs(story, item, url))) + _SEPARATOR

    def _generate_empty_summary(self, date: str, total_fetched: int, labels: dict) -> str:
        message = labels["empty_analyzed"].format(total=total_fetched)
        return f"# {labels['header']} - {date}\n\n> {message}\n\n{labels['empty_body']}"
