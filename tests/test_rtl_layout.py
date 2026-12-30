"""Directionality at Unicode paragraph, static page and digest delivery boundaries."""

import asyncio
from io import StringIO
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from rich.console import Console

from src.ai.localization import is_rtl, isolate, isolate_ltr
from src.cli.icons import get_icons
from src.models import Config
from src.services import pages, publisher
from src.storage.manager import StorageManager

LRI = "\u2066"
RLI = "\u2067"
FSI = "\u2068"
PDI = "\u2069"
DAY = "2026-07-01"


@pytest.mark.parametrize("code, expected", [
    ("ar", True), ("AR_eg", True), ("he-IL", True), ("fa", True), ("ur-PK", True),
    ("en", False), ("ru", False), ("zh-Hant", False), ("", False), ("article", False),
])
def test_language_recognition_uses_the_primary_subtag(code, expected):
    assert is_rtl(code) is expected


@pytest.fixture
def post(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)

    def write(language):
        path = pages.save_pages_post("# Daily\n\nتقرير\n\n## Weather", DAY, language)
        assert path.name == f"{DAY}-summary-{language}.md"
        _, front_matter, markdown = path.read_text(encoding="utf-8").split("---", 2)
        assert f'lang: "{language}"' in front_matter.splitlines()
        return markdown.strip()

    return write


@pytest.mark.parametrize("language", ["ar", "he-IL", "fa", "ur"])
def test_rtl_post_preserves_markdown_processing_inside_direction_block(post, language):
    content = post(language)
    opening, body = content.split("\n", 1)
    assert opening.startswith("<div ") and 'markdown="1"' in opening
    assert 'dir="rtl"' in opening and f'lang="{language}"' in opening
    assert "{% raw %}\nتقرير\n\n## Weather\n{% endraw %}" in body
    assert body.endswith("</div>")


@pytest.mark.parametrize("language", ["en", "zh", "no", "on"])
def test_ltr_post_quotes_yaml_language_and_needs_no_html_wrapper(post, language):
    assert post(language) == "{% raw %}\nتقرير\n\n## Weather\n{% endraw %}"


def test_each_paragraph_can_choose_its_own_direction():
    paragraph = "Build 7\nSee Appendix"
    original = f"{paragraph}\n\nالتقرير\n\n更新日志"
    expected = f"{LRI}{paragraph}{PDI}\n\nالتقرير\n\n{LRI}更新日志{PDI}"
    assert isolate_ltr(original, "ar") == expected
    assert isolate_ltr(original, "en") == original
    assert isolate(original, "he") == FSI + original + PDI
    assert isolate(original, "en") == original


@pytest.mark.parametrize("tag, latin", [
    ("#2026-issue", True), ("[4] #بحث", False), ("#1שלום", False),
    ("**API**", True), ("#中文", True), ("#123", True),
])
def test_tag_direction_ignores_initial_punctuation_and_digits(tag, latin):
    assert isolate_ltr(tag, "ar") == (LRI + tag + PDI if latin else tag)


@pytest.mark.parametrize("text", ["#API-تحديث", "#تحديث-API"])
def test_mixed_script_tags_defer_to_the_first_strong_character(text):
    assert isolate(text, "ar") == FSI + text + PDI


def test_mismatched_marks_cannot_span_paragraphs():
    raw = f"{RLI}North{PDI}\n \t\nדרום\n\n\nEast{PDI}"
    clean = f"{LRI}North{PDI}\n \t\nדרום\n\n\n{LRI}East{PDI}"
    assert isolate_ltr(raw, "he") == clean
    assert isolate_ltr(clean, "he") == clean
    assert isolate(raw, "he") == f"{FSI}North\n \t\nדרום\n\n\nEast{PDI}"


def test_publisher_preserves_language_per_email_when_switching_direction(monkeypatch):
    settings = Config(
        ai={"provider": "openai", "model": "offline", "api_key_env": "TEST_ONLY_AI",
            "languages": ["ar", "en"]},
        sources={},
        email={"enabled": True, "smtp_server": "relay.example.org",
               "imap_server": "inbox.example.org", "email_address": "news@example.org",
               "password_env": "TEST_ONLY_MAIL"},
    )
    storage = Mock(spec=StorageManager)
    storage.load_subscribers.return_value = ["reader@example.org"]
    profiles = SimpleNamespace(names={}, digest_order=lambda cfg: [])
    factory = Mock()
    monkeypatch.setattr(publisher, "EmailManager", factory)
    send = factory.return_value.send_daily_summary
    send.return_value = 1
    service = publisher.DigestPublisher(
        settings, storage, profiles, Console(file=StringIO()), get_icons("ascii"),
    )
    editions = asyncio.run(service.publish([], total_fetched=0, date=DAY))
    assert [edition.language for edition in editions] == ["ar", "en"]
    assert [sent.kwargs["language"] for sent in send.call_args_list] == ["ar", "en"]
    assert all(edition.deliveries["Email"].sent == 1 for edition in editions)
