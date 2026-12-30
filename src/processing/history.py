"""Read past Markdown digests into a searchable, per-batch archive."""

import asyncio
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
import html
import logging
import math
from pathlib import Path
import re
from typing import Any
import unicodedata
from urllib.parse import urldefrag

from ..ai.localization import LABELS
from ..common.links import encode_digest_url
from .deduplication import deduplication_url_key


logger = logging.getLogger(__name__)

_FILENAME = re.compile(r"newsradar-(\d{4}-\d\d-\d\d)(?:-.*)?\.md")
_ITEM = re.compile(
    r"^#{2,3}[ \t]+\[(?P<title>(?:\\.|[^\]\\\n])+)\]\((?P<url>https?://[^\s]+)\).*$",
    re.MULTILINE,
)
_TAG_LABELS = "|".join(re.escape(translation["tags"]) for translation in LABELS.values())
_TAGS = re.compile(rf"^\*\*(?:{_TAG_LABELS})\*\*[ \t]*[:：][ \t]*(.*)$", re.MULTILINE)
_SOURCE_LINE = re.compile(r"^[a-z_]+[ \t]+·")
_MARKDOWN_ESCAPE = re.compile(r"\\([!#*()+.\[\]{}_<>|\\\x60-])")
_SEPARATOR = re.compile(r"^---[ \t]*$", re.MULTILINE)

_FULLWIDTH_ASCII = {n: n - 0xFEE0 for n in range(0xFF01, 0xFF5F)}
_ARABIC_VOWEL_SIGNS = dict.fromkeys(range(0x064B, 0x0660))
_STOP_WORDS = frozenset("a an and are as at be by for from in is it of on or the to was with".split())

# Keep scripts separate at word boundaries, including in unspaced multilingual
# strings. Dots inside Latin names and version numbers carry information.
_LATIN = "a-z0-9À-ÖØ-öø-ɏḀ-ỿ"
_HAN = "々〆〇㐀-䶿一-鿿"
_KANA = "ぁ-ゖゝ-ゟァ-ヺー-ヿ"
_HANGUL = "가-힣"
_WORDS = re.compile(
    rf"(?P<latin>[{_LATIN}]+(?:\.[{_LATIN}]+)*[+#]*)"
    rf"|(?P<han>[{_HAN}]+)|(?P<kana>[{_KANA}]+)|(?P<hangul>[{_HANGUL}]+)"
    rf"|(?P<other>[^\W_{_LATIN}{_HAN}{_KANA}{_HANGUL}]+)"
)


def _plain_text(text: str) -> str:
    unescaped = _MARKDOWN_ESCAPE.sub(r"\1", text)
    return html.unescape(unescaped.replace("\x60", "")).strip()


def _tokenize(text: str) -> list[str]:
    folded = unicodedata.normalize("NFC", text).casefold().translate(_ARABIC_VOWEL_SIGNS)
    narrow = folded.translate(_FULLWIDTH_ASCII)
    tokens: list[str] = []
    for match in _WORDS.finditer(narrow):
        token = match.group()
        if match.lastgroup in ("han", "kana", "hangul") and len(token) > 1:
            tokens.extend(token[i:i + 2] for i in range(len(token) - 1))
        elif token not in _STOP_WORDS or folded[match.start():match.end()] != token:
            # Full-width abbreviations such as ＩＴ can be meaningful terms.
            tokens.append(token)
    return tokens


def _url_key(url: str) -> object:
    try:
        return deduplication_url_key(encode_digest_url(url))
    except ValueError:
        # A malformed port in one historical link need not invalidate the file.
        try:
            return urldefrag(url).url.rstrip("/")
        except ValueError:
            return url.partition("#")[0].rstrip("/")


@dataclass(frozen=True)
class HistoryEntry:
    title: str
    url: str
    summary: str
    digest_date: date
    filename: str
    terms: Counter[str]

    def result(self) -> dict[str, str]:
        excerpt = (self.summary or self.title)[:500]
        return {
            "title": f"{self.digest_date.isoformat()} — {self.title}",
            "url": self.url,
            "text": (
                f"NewsRadar archive: {self.filename}. "
                "Date is the digest date, not a verified event date.\n"
                f"Archived summary: {excerpt}"
            ),
        }


def _primary_paragraph(body: str) -> str:
    # Secondary blocks, discussions and links are not evidence about the
    # original event. Without a primary block, use the headline alone.
    paragraph = re.split(r"\n[ \t]*\n", body.strip(), maxsplit=1)[0]
    plain = _plain_text(paragraph)
    if paragraph.startswith(("*", "#", "---")) or _SOURCE_LINE.match(plain):
        return ""
    return plain


def _stories(markdown: str, day: date, filename: str) -> Iterator[HistoryEntry]:
    headings = list(_ITEM.finditer(markdown))
    for i, heading in enumerate(headings):
        stop = headings[i + 1].start() if i + 1 < len(headings) else len(markdown)
        body = _SEPARATOR.split(markdown[heading.end():stop], maxsplit=1)[0]
        title = _plain_text(heading["title"])
        summary = _primary_paragraph(body)
        tags = " ".join(_TAGS.findall(body))
        headline = Counter(_tokenize(title))
        terms = headline + headline
        terms.update(_tokenize(summary))
        terms.update(_tokenize(_plain_text(tags)))
        yield HistoryEntry(title, html.unescape(heading["url"]), summary, day, filename, terms)


def _read_entries(directory: Path) -> list[HistoryEntry]:
    index: list[HistoryEntry] = []
    for file in sorted(directory.glob("newsradar-*.md")):
        match = _FILENAME.fullmatch(file.name)
        if not match or not file.is_file():
            continue
        try:
            day = date.fromisoformat(match[1])
        except ValueError:
            continue
        try:
            markdown = file.read_text(encoding="utf-8")
        except (OSError, UnicodeError) as error:
            logger.warning("Skipping unreadable digest %s (%s)", file.name, type(error).__name__)
            continue
        index.extend(_stories(markdown, day, file.name))
    return index


def _rank(entries: list[HistoryEntry], query: str) -> list[HistoryEntry]:
    """BM25 over this time window, with newer digests winning ties."""
    wanted = set(_tokenize(query))
    if not entries or not wanted:
        return []

    frequency: Counter[str] = Counter()
    sizes = []
    for story in entries:
        sizes.append(story.terms.total())
        frequency.update(wanted.intersection(story.terms))
    if not frequency:
        return []

    n = len(entries)
    mean_size = sum(sizes) / n
    weights = {
        word: math.log((n + 1) / (count + 0.5))
        for word, count in sorted(frequency.items())
    }
    k1, b = 1.2, 0.75
    ranked = []
    for story, length in zip(entries, sizes):
        adjustment = k1 * (1 - b + b * length / mean_size)
        score = 0.0
        for word, weight in weights.items():
            hits = story.terms[word]
            if hits:
                score += weight * (k1 + 1) * hits / (adjustment + hits)
        if score > 0:
            ranked.append((score, story.digest_date, story))
    ranked.sort(key=lambda row: row[:2], reverse=True)
    return [story for _, _, story in ranked]


def search_term(tool: str, arguments: dict[str, Any]) -> str:
    raw = arguments.get("query")
    if isinstance(raw, str) and (term := raw.strip()):
        return term
    raise ValueError(f"{tool} requires a non-empty query")


class HistorySearchTool:
    name = "history_search"

    def __init__(self, summaries_dir: Path | None = None):
        self.summaries_dir = summaries_dir
        self._entries: list[HistoryEntry] | None = None
        self._load_lock = asyncio.Lock()

    @staticmethod
    def validate_arguments(arguments: dict[str, Any]) -> None:
        search_term(HistorySearchTool.name, arguments)
        days = arguments.get("days", 90)
        if type(days) is not int or not 1 <= days <= 365:
            raise ValueError("history_search days must be an integer from 1 to 365")

    async def _archive(self) -> list[HistoryEntry]:
        if self.summaries_dir is None:
            return []
        async with self._load_lock:
            if self._entries is None:
                self._entries = await asyncio.to_thread(_read_entries, self.summaries_dir)
            return self._entries

    async def execute(
        self,
        arguments: dict[str, Any],
        *,
        before: date | None = None,
        exclude_url: str = "",
    ) -> list[dict[str, str]]:
        self.validate_arguments(arguments)
        today = datetime.now(timezone.utc).date()
        end = min(today, before) if before else today
        start = end - timedelta(days=arguments.get("days", 90))
        eligible = [row for row in await self._archive() if start <= row.digest_date < end]
        seen = {_url_key(exclude_url)} if exclude_url else set()
        results: list[dict[str, str]] = []
        for row in _rank(eligible, arguments["query"]):
            key = _url_key(row.url)
            if key in seen:
                continue
            seen.add(key)
            results.append(row.result())
            if len(results) == 3:
                break
        return results
