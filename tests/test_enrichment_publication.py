"""Run the publication pipeline with local fixtures at each external boundary."""

import asyncio
import re
from datetime import datetime, timezone
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from rich.console import Console

from src import models, orchestrator
from src.ai.enricher import EnrichmentBatchResult
from src.ai.tokens import record_usage, reset_usage
from src.cli.icons import get_icons
from src.processing.profiles import ProfileRegistry
from src.scrapers.collector import FetchReport, SourceFetchOutcome
from src.services import pages, publisher
from src.services.webhook import WebhookDeliveryResult, WebhookDeliveryStatus
from src.services.wechat import WeChatDeliveryResult, WeChatDeliveryStatus
from src.storage.manager import StorageManager


DATE = "2026-03-18"


def article(name="Mercury", *, score=9, languages=("zh", "en")):
    artifacts = {}
    for lang in languages:
        block = models.ContentBlock(id="summary", title="Survey", content=f"Body {name} {lang}")
        artifacts[lang] = models.ContentArtifact(
            language=lang, title=f"Atlas {name} {lang}", blocks=[block]
        )
    return models.ContentItem(
        id=name, title=name, source_type="hackernews", profile="tech-news",
        url=f"https://maps.example/{name}",
        published_at=datetime(2026, 3, 18, tzinfo=timezone.utc),
        processing=models.ProcessingResult(
            classification=models.ClassificationResult(profile="tech-news", method="source_override"),
            analysis=models.ContentAnalysis(score=score, reason="Original", summary="Update"),
            artifacts=artifacts,
        ),
    )


@pytest.fixture(scope="module")
def registry():
    return ProfileRegistry.load(Path("profiles"), "tech-news")


@pytest.fixture
def channels(tmp_path, registry, monkeypatch):
    settings = models.Config(
        ai=models.AIConfig(
            provider="openai", model="fixture", api_key_env="UNUSED", languages=["zh", "en"]
        ),
        sources=models.SourcesConfig(),
        processing=models.ProcessingConfig(
            profile_settings={"tech-news": models.ProfileSettingsConfig(threshold=5, topic_dedup=False)}
        ),
        email=models.EmailConfig(
            enabled=True, smtp_server="smtp.example", imap_server="imap.example",
            email_address="robot@example.org",
        ),
        webhook=models.WebhookConfig(enabled=True, url_env="UNUSED", languages=["en"]),
        wechat=models.WeChatConfig(enabled=True, languages=["zh"]),
    )
    storage = Mock(spec=StorageManager)
    storage.summaries_dir = tmp_path
    storage.save_daily_summary.return_value = tmp_path / "private.md"
    storage.load_subscribers.return_value = ["east@example.org", "west@example.org"]
    mail = Mock(config=settings.email)
    mail.send_daily_summary.return_value = 2
    web = AsyncMock()
    web.send_daily_summary.side_effect = [[], [WebhookDeliveryResult(WebhookDeliveryStatus.SUCCESS)]]
    chat = AsyncMock()
    chat.send_daily_summary.side_effect = [
        WeChatDeliveryResult(WeChatDeliveryStatus.SUCCESS),
        WeChatDeliveryResult(WeChatDeliveryStatus.SKIPPED, language_filtered=True),
    ]
    stage = Mock(return_value=tmp_path / "post.md")
    monkeypatch.setattr(publisher, "EmailManager", Mock(return_value=mail))
    monkeypatch.setattr(publisher, "WebhookNotifier", Mock(return_value=web))
    monkeypatch.setattr(publisher, "WeChatNotifier", Mock(return_value=chat))
    monkeypatch.setattr(publisher, "save_pages_post", stage)
    monkeypatch.setattr(orchestrator, "create_ai_client", Mock(return_value=Mock()))
    console = Console(file=StringIO(), width=180, force_terminal=False)
    reset_usage()
    try:
        yield SimpleNamespace(
            config=settings, registry=registry, storage=storage, console=console,
            mail=mail, web=web, chat=chat, stage=stage,
        )
    finally:
        reset_usage()


@pytest.fixture
def execute(channels, monkeypatch):
    def run(items, *, failed=(), pages_export=False):
        app = orchestrator.NewsRadarOrchestrator(
            channels.config, channels.storage, channels.console, profiles=channels.registry
        )
        report = FetchReport([SourceFetchOutcome("hackernews", "success", items)])
        app.collect_for_digest = AsyncMock(return_value=(report, items))

        async def analyze(batch):
            record_usage("survey", 23, 11)
            return batch

        async def enrich(batch):
            return EnrichmentBatchResult(
                succeeded_ids=[entry.id for entry in batch if entry.id not in failed],
                failures={key: "invalid artifact" for key in failed},
            )

        monkeypatch.setattr(orchestrator.ContentAnalyzer, "analyze_batch", AsyncMock(side_effect=analyze))
        monkeypatch.setattr(orchestrator.ContentEnricher, "enrich_batch", AsyncMock(side_effect=enrich))
        asyncio.run(app.run(force_hours=24, export_pages=pages_export))
        return channels.console.file.getvalue()

    return run


def publish(channels, items, *, stage=False):
    service = publisher.DigestPublisher(
        channels.config, channels.storage, channels.registry, channels.console, get_icons()
    )
    service.check_subscriptions()
    return asyncio.run(service.publish(items, total_fetched=6, date=DATE, copy_for_pages=stage))


def test_run_summary_excludes_previous_usage_and_filtered_deliveries(execute):
    record_usage("previous-engine", 150, 500)
    output = execute([article()])
    assert "34" in output and "23" in output and "11" in output and "survey" in output
    assert "previous-engine" not in output
    assert "Webhook skipped" in output and "WeChat skipped" in output
    assert "completed successfully" in output


@pytest.mark.parametrize(
    "failure, message",
    [("mail", "Email 1/2"), ("hook", "Webhook 1/2"), ("chat", "WeChat 0/1"),
     ("copy", "Pages copy failed: ZH, EN")],
)
def test_local_archive_and_other_deliveries_survive_failure(execute, channels, failure, message):
    if failure == "mail":
        channels.mail.send_daily_summary.return_value = 1
    elif failure == "hook":
        channels.web.send_daily_summary.side_effect = [
            [],
            [WebhookDeliveryResult(WebhookDeliveryStatus.SUCCESS),
             WebhookDeliveryResult(WebhookDeliveryStatus.HTTP_FAILURE)],
        ]
    elif failure == "chat":
        channels.chat.send_daily_summary.side_effect = [
            WeChatDeliveryResult(WeChatDeliveryStatus.NETWORK_FAILURE),
            WeChatDeliveryResult(WeChatDeliveryStatus.SKIPPED, language_filtered=True),
        ]
    else:
        channels.stage.side_effect = OSError("read-only site")
    output = execute([article()], pages_export=True)
    assert "completed with warnings" in output
    assert message in output
    assert channels.storage.save_daily_summary.call_count == 2
    assert channels.mail.send_daily_summary.call_count == 2
    assert channels.web.send_daily_summary.await_count == 2
    assert channels.chat.send_daily_summary.await_count == 2


@pytest.mark.parametrize("export", [True, False])
def test_failed_item_is_absent_from_all_outputs(execute, channels, export):
    failed = article("Venus[red]", languages=())
    output = execute([article(), failed], failed=[failed.id], pages_export=export)
    assert failed.id in output
    assert "completed with warnings" in output
    assert channels.stage.call_count == (2 if export else 0)
    local = channels.storage.save_daily_summary.call_args_list
    assert len(local) == 2
    for index, archived in enumerate(local):
        summary = archived.args[1]
        assert "Mercury" in summary and "Venus" not in summary
        assert channels.mail.send_daily_summary.call_args_list[index].args[0] == summary
        assert channels.chat.send_daily_summary.await_args_list[index].args[0] == summary
        request = channels.web.send_daily_summary.await_args_list[index].kwargs
        assert request["summary"] == summary
        assert request["all_items_count"] == 2
        assert [item.id for item in request["important_items"]] == ["Mercury"]
        if export:
            assert channels.stage.call_args_list[index].args[0] == summary


@pytest.mark.parametrize("analysis", [True, False])
def test_total_processing_failure_prevents_publication(execute, channels, analysis):
    item = article("Mars", score=None if analysis else 8, languages=())
    with pytest.raises(RuntimeError, match="analysis" if analysis else "Enrichment"):
        execute([item], failed=[] if analysis else [item.id], pages_export=True)
    channels.storage.save_daily_summary.assert_not_called()
    channels.stage.assert_not_called()
    channels.web.send_daily_summary.assert_not_awaited()
    channels.chat.send_daily_summary.assert_not_awaited()
    channels.mail.send_daily_summary.assert_not_called()


def test_low_scores_allow_a_genuinely_empty_issue(execute, channels):
    text = execute([article(score=2)])
    assert "completed successfully" in text
    assert channels.storage.save_daily_summary.call_count == 2
    for sent in channels.web.send_daily_summary.await_args_list:
        assert sent.kwargs["important_items"] == []
        assert sent.kwargs["all_items_count"] == 1
        assert "Mercury" not in sent.kwargs["summary"]


def test_no_implicit_public_copy(channels):
    reports = publish(channels, [article()])
    assert [issue.pages_saved for issue in reports] == [None, None]
    channels.stage.assert_not_called()
    assert channels.storage.save_daily_summary.call_count == 2


def test_partial_language_coverage_is_filtered_per_issue(channels):
    chinese = article("Mars", languages=("zh",))
    english = article("Venus", languages=("en",))
    reports = publish(channels, [chinese, english])
    assert [report.language for report in reports] == ["zh", "en"]
    for sent in channels.web.send_daily_summary.await_args_list:
        payload = sent.kwargs
        chosen, excluded = (chinese, english) if payload["lang"] == "zh" else (english, chinese)
        assert [item.id for item in payload["important_items"]] == [chosen.id]
        assert chosen.id in payload["summary"] and excluded.id not in payload["summary"]


@pytest.mark.parametrize("smtp, imap", [(False, True), (True, False), (True, True)])
def test_mail_and_subscription_switches(channels, smtp, imap):
    channels.config.email.enabled = smtp
    channels.config.email.imap_enabled = imap
    reports = publish(channels, [article()])
    assert channels.mail.check_subscriptions.call_count == int(smtp and imap)
    assert channels.mail.send_daily_summary.call_count == (2 if smtp else 0)
    for report in reports:
        assert ("Email" in report.deliveries) == smtp


def assert_liquid_is_inert(staged):
    # Ignore raw spans as Jekyll would. Only literal tag openers may remain executable.
    assert staged.startswith("{% raw %}") and staged.rstrip().endswith("{% endraw %}")
    executable = re.sub(r"{% raw %}.*?{%-?\s*endraw\s*-?%}", "", staged, flags=re.DOTALL)
    assert "include" not in executable and "site.hidden" not in executable
    assert "{%" not in executable.replace("{{ '{%' }}", "")


@pytest.mark.parametrize("escape", ["{%endraw%}", "{%- endraw -%}", "{%  endraw %}", "{% endraw -%}"])
def test_raw_breakout_variants_remain_literal(escape):
    payload = f"Visible {escape} " + "{% include local.md %} {{ site.hidden }}"
    post = pages._escape_jekyll_liquid(payload)
    assert "Visible" in post and "local.md" in post
    assert_liquid_is_inert(post)


def test_only_pages_wraps_the_untrusted_markdown(channels, monkeypatch, tmp_path):
    payload = "Visible\n{% endraw %}{% include local.md %} {{ site.hidden }}"
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(publisher, "save_pages_post", pages.save_pages_post)
    monkeypatch.setattr(publisher.DailySummarizer, "generate_summary", AsyncMock(return_value=payload))
    issues = publish(channels, [article()], stage=True)
    assert [issue.pages_saved for issue in issues] == [True, True]
    for issue in issues:
        post = tmp_path / "docs" / "_posts" / f"{DATE}-summary-{issue.language}.md"
        text = post.read_text(encoding="utf-8")
        assert "Visible" in text and "local.md" in text
        assert_liquid_is_inert(text[text.index("{% raw %}"):])
    for local, mail, hook, chat in zip(
        channels.storage.save_daily_summary.call_args_list,
        channels.mail.send_daily_summary.call_args_list,
        channels.web.send_daily_summary.await_args_list,
        channels.chat.send_daily_summary.await_args_list,
        strict=True,
    ):
        assert local.args[1] == mail.args[0] == hook.kwargs["summary"] == chat.args[0] == payload
