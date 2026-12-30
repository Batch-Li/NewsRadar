"""Exercise webhook command parsing and exit status using an in-memory endpoint."""

import sys
from io import StringIO
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import httpx
import pytest
from rich.console import Console

from src.models import WebhookConfig
from src.services import webhook, webhook_cli as cli

ENV = "TEST_WEBHOOK_CLI_DESTINATION"


@pytest.fixture
def command(monkeypatch):
    stream = StringIO()
    console = Console(file=stream, width=180)
    monkeypatch.setattr(console, "print_exception", Mock())
    monkeypatch.setattr(cli, "console", console)
    monkeypatch.setattr(cli, "load_dotenv", Mock())
    monkeypatch.setattr(cli, "configure_logging", Mock())
    monkeypatch.setenv(ENV, "https://hooks.slack.com/services/a/b/sample-hook?private=1")
    config = SimpleNamespace(
        ai=SimpleNamespace(languages=["ru", "zh"]),
        display=SimpleNamespace(icon_style="ascii"),
        webhook=WebhookConfig(enabled=True, url_env=ENV, request_body={"text": "#{message_kind}"}),
    )
    storage = Mock()
    storage.return_value.load_config.return_value = config
    monkeypatch.setattr(cli, "StorageManager", storage)
    request = AsyncMock(return_value=httpx.Response(204))
    monkeypatch.setattr(webhook, "safe_request", request)

    def execute(*args):
        monkeypatch.setattr(sys, "argv", ["newsradar-webhook", *args])
        try:
            cli.main()
        except SystemExit as end:
            return end.code
        return 0

    return SimpleNamespace(run=execute, config=config, storage=storage,
                           output=stream.getvalue, request=request)


@pytest.mark.parametrize("setting", [None, WebhookConfig(enabled=False, url_env=ENV)])
def test_unavailable_channel_has_enable_hint(command, setting):
    command.config.webhook = setting
    assert command.run() == 1
    assert "webhook.enabled" in command.output()
    command.request.assert_not_awaited()


def test_default_language_and_overrides_are_passed_to_runner(command, monkeypatch):
    runner = AsyncMock()
    monkeypatch.setattr(cli, "_run_test", runner)
    assert command.run() == 0
    runner.assert_awaited_once_with(command.config.webhook, "ru", False, None, "ascii")
    assert command.run("-d", "state", "-c", "other.json", "--lang", "zh",
                       "--delivery", "summary_and_items", "--dry-run") == 0
    command.storage.assert_called_with(data_dir="state", config_path="other.json")
    runner.assert_awaited_with(command.config.webhook, "zh", True, "summary_and_items", "ascii")


def test_missing_environment_is_a_cli_error(command, monkeypatch):
    monkeypatch.delenv(ENV)
    assert command.run() == 1
    command.request.assert_not_awaited()
    assert ENV in command.output()


def test_failure_is_reported_after_the_rest_of_the_batch(command):
    command.request.side_effect = [
        httpx.Response(200), httpx.Response(502), httpx.Response(200),
    ]
    assert command.run("--delivery", "summary_and_items") == 1
    assert command.request.await_count == 3
    assert "502" in command.output()


def test_sent_and_language_exclusion_have_success_exit(command):
    command.config.webhook.languages = ["zh"]
    assert command.run("--lang", "en") == 0
    command.request.assert_not_awaited()
    assert command.run("--lang", "zh") == 0
    command.request.assert_awaited_once()


def test_dry_run_preserves_literal_tags_and_hides_private_fields(command):
    command.config.webhook.request_body = {"message": "[bold]#{message_kind}[/bold]"}
    command.config.webhook.headers = "X-Note: [red]label[/red]\nAuthorization: fixture-auth"
    assert command.run("--dry-run") == 0
    command.request.assert_not_awaited()
    preview = command.output()
    assert "[bold]summary[/bold]" in preview and "[red]label[/red]" in preview
    assert all(hidden not in preview for hidden in ("sample-hook", "private=1", "fixture-auth"))


def test_rich_tags_in_unhandled_error_are_printed_verbatim(command, monkeypatch):
    label = "[bold]bad argument[/bold]"
    monkeypatch.setattr(cli, "_run_test", AsyncMock(side_effect=RuntimeError(label)))
    assert command.run() == 1
    assert label in command.output()
