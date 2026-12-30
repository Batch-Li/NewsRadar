"""Wizard input, merging, and persistence against a temporary data directory."""

import json
import sys
from io import StringIO
from pathlib import Path
from unittest.mock import Mock

import pytest
from rich.console import Console

from src.ai.chatgpt_auth import ChatGPTAuth
from src.models import AIConfig, AIProvider, CHART_DIGEST_LIMIT, CHART_FETCH_LIMIT, Config
from src.setup import wizard


def entry(kind, **settings):
    return {"type": kind, "config": settings, "description": kind}


@pytest.fixture
def local():
    return AIConfig(provider="ollama", model="offline", api_key_env="")


@pytest.fixture(autouse=True)
def interactive(monkeypatch, tmp_path):
    output = StringIO()
    monkeypatch.setattr(wizard, "console", Console(file=output, color_system=None, width=160))
    monkeypatch.setattr(wizard, "load_dotenv", Mock())
    monkeypatch.setattr(wizard, "configure_logging", Mock())
    monkeypatch.setattr(wizard.Confirm, "ask", Mock(return_value=True))
    monkeypatch.setenv("NEWSRADAR_CHATGPT_AUTH_DIR", str(tmp_path / "auth"))
    return output


@pytest.mark.parametrize(
    "answers, expected",
    [
        (["ollama", "coast", "", "", "zh, en"], {"api_key_env": "", "model": "coast"}),
        (
            ["azure", "lake", "UNIT_KEY", "UNIT_ENDPOINT", "2025-01-01", "zh,en"],
            {"model": "lake", "api_key_env": "UNIT_KEY", "azure_endpoint_env": "UNIT_ENDPOINT",
             "api_version": "2025-01-01"},
        ),
    ],
)
def test_provider_specific_questions_produce_reloadable_configs(monkeypatch, answers, expected):
    monkeypatch.setattr(wizard.Prompt, "ask", Mock(side_effect=answers))
    result = AIConfig.model_validate_json(wizard.configure_ai().model_dump_json())
    assert result.provider.value == answers[0]
    assert result.languages == ["zh", "en"]
    assert expected.items() <= result.model_dump().items()


def test_recommendations_require_a_credential_only_for_hosted_key_based_models(local, monkeypatch):
    hosted = AIConfig(provider="openai", model="coast", api_key_env="WIZARD_FAKE_API_KEY")
    monkeypatch.delenv("WIZARD_FAKE_API_KEY", raising=False)
    assert wizard._ai_recommendations_available(local)
    assert not wizard._ai_recommendations_available(hosted)
    monkeypatch.setenv("WIZARD_FAKE_API_KEY", "offline")
    assert wizard._ai_recommendations_available(hosted)


def test_chatgpt_selection_remembers_login_and_catalog_slug(monkeypatch):
    session = {"client_id": "fixture-reader", "connected": True, "plan_usage": True}
    login = Mock(return_value=session)
    catalog = Mock(return_value=[
        {"slug": "coast", "display_name": "Coast"},
        {"slug": "lake", "display_name": "Lake"},
    ])
    answers = Mock(side_effect=["openai-chatgpt", "lake", "fr"])
    monkeypatch.setattr(ChatGPTAuth, "sign_in", login)
    monkeypatch.setattr(ChatGPTAuth, "models", catalog)
    monkeypatch.setattr(wizard.Prompt, "ask", answers)
    config = wizard.configure_ai()
    login.assert_called_once()
    catalog.assert_called_once_with("fixture-reader")
    assert config.provider is AIProvider.OPENAI_CHATGPT
    assert (config.model, config.chatgpt_account, config.api_key_env) == ("lake", "fixture-reader", "")
    assert config.languages == ["fr"]


def test_untrusted_description_is_literal_and_toggle_uses_display_order(monkeypatch, interactive):
    first = entry("github_user", username="atlas")
    second = {**entry("telegram", channel="lake"), "description": "[blue]Coast[/blue]"}
    monkeypatch.setattr(wizard.Prompt, "ask", Mock(return_value="1"))
    assert wizard.select_sources([first], [second]) == [second]
    assert second["description"] in interactive.getvalue()


def test_starting_profiles_align_with_the_distributed_example(local):
    example = Path(__file__).resolve().parents[1] / "data" / "config.example.json"
    expected = json.loads(example.read_text(encoding="utf-8"))["processing"]
    initial = wizard.build_config(local, [])
    assert initial.processing.model_dump() == expected
    assert wizard._count_sources(initial) == 0
    assert not initial.sources.hackernews.enabled


def test_chart_group_defaults_and_manual_overrides_survive_merge(local):
    original = wizard.build_config(local, [entry("bilibili")])
    chart = original.sources.bilibili
    assert chart.fetch_limit == CHART_FETCH_LIMIT
    assert chart.fetch_comments > 0
    assert chart.profile == "social-trends"
    assert original.digest.category_groups["bilibili"].limit == CHART_DIGEST_LIMIT
    chart.profile = "local-role"
    chart.fetch_limit = 4
    original.digest.category_groups["bilibili"].limit = 2
    proposed = wizard.build_config(local, [entry("bilibili"), entry("zhihu"), entry("hackernews")])
    merged = wizard.merge_configs(proposed, original)
    assert merged.sources.zhihu.enabled and merged.sources.hackernews.enabled
    assert merged.sources.bilibili.fetch_limit == 4
    assert merged.sources.bilibili.profile == "local-role"
    assert merged.digest.category_groups["bilibili"].limit == 2
    assert wizard._count_sources(merged) == 3


def test_adding_filters_keeps_distinct_trending_views(local):
    daily = entry("github_trending", since="daily", language="Python", spoken_language="en")
    weekly = entry("github_trending", since="weekly", language="Python", spoken_language="en")
    regional = entry("github_trending", since="daily", language="Python", spoken_language="fr")
    saved = wizard.build_config(local, [daily])
    merged = wizard.merge_configs(wizard.build_config(local, [daily, weekly, regional, weekly]), saved)
    views = [(s.since, s.spoken_language) for s in merged.sources.github]
    assert views == [("daily", "en"), ("weekly", "en"), ("daily", "fr")]


def test_merge_is_incremental_and_preserves_existing_routes_and_user_settings(local):
    feed = entry("rss", name="Sky", url="https://example.org/sky")
    saved = wizard.build_config(local, [feed, feed])
    saved.sources.rss[0].profile = "observer"
    saved.sources.rss[1].profile = "astronomy"
    saved.sources.telegram.enabled = False
    saved.sources.reddit.enabled = False
    saved.processing.default_profile = "observer"
    saved.collection.time_window_hours = 6
    saved.display.icon_style = "ascii"
    saved.digest.max_items = 12
    unchanged = saved.model_dump(exclude={"sources", "ai"})
    additions = [
        feed,
        entry("rss", name="Clouds", url="https://example.org/clouds"),
        entry("github_repo", owner="sky", repo="charts"),
        entry("reddit_subreddit", subreddit="weather"),
        entry("reddit_user", username="station"),
        entry("telegram", channel="coast"),
    ]
    proposed = wizard.build_config(local.model_copy(update={"model": "other"}), additions)
    merged = wizard.merge_configs(proposed, saved)
    merged = wizard.merge_configs(proposed, merged)
    assert merged.model_dump(exclude={"sources", "ai"}) == unchanged
    assert merged.ai == proposed.ai
    assert [feed.profile for feed in merged.sources.rss] == ["observer", "astronomy", None]
    assert merged.sources.reddit.enabled and merged.sources.telegram.enabled
    assert merged.sources.enabled_target_counts() == {"rss": 3, "github": 1, "reddit": 2, "telegram": 1}
    merged.sources.reddit.enabled = False
    merged.sources.telegram.channels[0].enabled = False
    assert wizard._count_sources(merged) == 4


@pytest.fixture
def cli(tmp_path, monkeypatch, local):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(wizard, "configure_ai", Mock(return_value=local))
    monkeypatch.setattr(wizard, "get_interests", Mock(return_value="weather"))
    monkeypatch.setattr(wizard, "_ai_recommendations_available", Mock(return_value=False))
    monkeypatch.setattr(wizard, "load_presets", Mock(return_value={"domains": []}))
    monkeypatch.setattr(wizard, "select_sources", Mock(return_value=[entry("hackernews")]))

    def invoke(*flags):
        monkeypatch.setattr(sys, "argv", ["newsradar-wizard", *flags])
        wizard.main()

    return invoke


@pytest.mark.parametrize("custom, has_presets", [(False, False), (True, True), (True, False)])
def test_cli_writes_selected_sources_and_uses_local_presets_when_present(cli, custom, has_presets):
    folder = Path("night" if custom else "data")
    destination = folder / ("watch.json" if custom else "config.json")
    if has_presets:
        folder.mkdir()
        (folder / "presets.json").write_text('{"domains":[]}', encoding="utf-8")
    flags = ["-d", str(folder), "-c", str(destination)] if custom else []
    cli(*flags, "--log-level", "debug")
    wizard.configure_logging.assert_called_once_with(wizard.console, level="DEBUG")
    expected = folder / "presets.json" if has_presets else Path("data/presets.json")
    assert Path(wizard.load_presets.call_args.kwargs["presets_path"]) == expected
    result = Config.model_validate_json(destination.read_text(encoding="utf-8"))
    assert result.sources.hackernews.enabled


@pytest.mark.parametrize("source", ["{broken", '{"ai": 12}'])
def test_bad_previous_file_is_untouched_and_prompts_never_open(cli, source):
    path = Path("night.json")
    path.write_text(source, encoding="utf-8")
    with pytest.raises(SystemExit) as stopped:
        cli("-c", str(path))
    assert stopped.value.code == 1
    wizard.configure_ai.assert_not_called()
    assert path.read_text(encoding="utf-8") == source


def test_environment_placeholders_survive_a_wizard_merge(cli, monkeypatch, local):
    name = "WIZARD_UNIT_FEED"
    url = "https://weather.example/feed"
    wizard.load_dotenv.side_effect = lambda *a, **kw: monkeypatch.setenv(name, url)
    before = wizard.build_config(local, [entry("rss", name="Weather", url=url)])
    path = Path("night.json")
    placeholder = "$" + "{" + name + "}"
    path.write_text(before.model_dump_json().replace(url, placeholder), encoding="utf-8")
    cli("--config", str(path))
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert saved["sources"]["rss"][0]["url"] == placeholder
    assert saved["sources"]["hackernews"]["enabled"]
