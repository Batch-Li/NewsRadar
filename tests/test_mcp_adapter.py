"""Exercise the service boundary with self-contained workspaces and wire payloads."""

import json
import os
import sys
from pathlib import Path

import pytest

from src.mcp import newsradar_adapter as adapter
from src.mcp.errors import NewsRadarMcpError
from src.models import Comment, Config, ContentItem, RETIRED_SOURCE_TYPES, SOURCE_REGISTRY, SourceType


def preferences(**sources):
    return Config(
        ai={"provider": "openai", "model": "offline", "api_key_env": "NR_ADAPTER_KEY"},
        sources=sources,
    )


@pytest.fixture
def catalog():
    return preferences(
        **{key: {"enabled": True} for key in (
            "weibo", "zhihu", "douyin", "bilibili", "baidu", "toutiao",
            "gdelt", "google_news", "hackernews",
        )},
        github=[{"type": "trending"}],
        rss=[{"name": "Releases", "url": "https://publisher.example.org/feed"}],
        reddit={"subreddits": [{"subreddit": "science"}]},
        telegram={"channels": [{"channel": "broadcast"}]},
        twitter={"keywords": ["computing"]},
        bluesky={"enabled": True, "users": [{"handle": "editor.example.org"}]},
        mastodon={"enabled": True, "hashtags": [{"tag": "culture"}]},
        openbb={"enabled": True, "watchlists": [{"name": "Funds", "symbols": ["ABC"]}]},
    )


def test_resolve_newsradar_path_accepts_explicit_repo():
    project = Path(__file__).resolve().parents[1]
    assert adapter.resolve_newsradar_path(str(project)) == project


def test_workspace_supplies_data_and_environment_without_loading_code(tmp_path, monkeypatch):
    data = tmp_path / "data"
    data.mkdir()
    (data / "config.json").write_text(preferences().model_dump_json())
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "__init__.py").write_text("raise RuntimeError('workspace code imported')")
    (data / "mcp-secrets.json").write_text('{"NR_ADAPTER_ROLE": "reader"}')
    monkeypatch.setattr(os, "environ", {"HOME": str(tmp_path)})
    monkeypatch.setattr(adapter, "load_dotenv", lambda *args, **kwargs: False)
    before = sys.path.copy()
    root = adapter.resolve_newsradar_path(str(tmp_path))
    adapter.load_environment(root)
    assert os.environ["NR_ADAPTER_ROLE"] == "reader"
    assert sys.path == before
    config = adapter.resolve_config_path(root)
    assert adapter.make_storage(config).load_config().ai.model == "offline"


def test_explicit_missing_workspace_does_not_fall_back(tmp_path):
    with pytest.raises(NewsRadarMcpError) as err:
        adapter.resolve_newsradar_path(str(tmp_path / "not-present"))
    assert err.value.code == "HZ_INVALID_NEWSRADAR_PATH"


def test_resolve_config_path_defaults_to_repo_data_config(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    with pytest.raises(NewsRadarMcpError) as err:
        adapter.resolve_config_path(tmp_path)
    assert err.value.code == "HZ_CONFIG_NOT_FOUND"
    default = folder / "config.json"
    default.write_text("{}")
    alt = tmp_path / "alternative.json"
    alt.write_text("{}")
    assert adapter.resolve_config_path(tmp_path) == default.resolve()
    assert adapter.resolve_config_path(tmp_path, alt.name) == alt.resolve()


def test_load_mcp_secrets_loads_generic_env_keys(tmp_path, monkeypatch):
    monkeypatch.setattr(os, "environ", {"NR_VALUE": "already set"})
    directory = tmp_path / "data"
    directory.mkdir()
    file = directory / "mcp-secrets.json"
    file.write_text(json.dumps({"NR_VALUE": "file", "NR_VENDOR_2": "some value", "bad-name": "bad"}))
    adapter._load_mcp_secrets(tmp_path)
    assert os.environ == {"NR_VALUE": "already set", "NR_VENDOR_2": "some value"}
    adapter._load_mcp_secrets(tmp_path, override=True)
    assert os.environ["NR_VALUE"] == "file"
    file.write_text('{"NR_ARRAY": [1]}')
    with pytest.raises(NewsRadarMcpError) as err:
        adapter._load_mcp_secrets(tmp_path)
    assert err.value.code == "HZ_SECRETS_INVALID"


def test_load_config_expands_env_vars(tmp_path, monkeypatch):
    monkeypatch.setenv("NR_DOMAIN", "news.example.org")
    payload = preferences().model_dump(mode="json")
    payload["sources"]["rss"] = [{"name": "Data", "url": "https://${NR_DOMAIN}/feed"}]
    path = tmp_path / "local.json"
    path.write_text(json.dumps(payload))
    assert str(adapter.load_config(path).sources.rss[0].url) == "https://news.example.org/feed"


def test_apply_source_filter_handles_twitter_and_openbb(catalog):
    subset, selected, unknown = adapter.apply_source_filter(
        catalog, ["twitter", " OpenBB ", "Other", "twitter", "OTHER"]
    )
    assert set(selected) == {"openbb", "twitter"}
    assert unknown == ["other"]
    assert set(adapter.get_enabled_sources(subset)) == set(selected)
    assert subset.sources.openbb.watchlists[0].symbols == ["ABC"]
    assert catalog.sources.hackernews.enabled


def test_mcp_source_registry_covers_model_source_types():
    active = {source.value for source in SourceType} - RETIRED_SOURCE_TYPES
    assert adapter.VALID_SOURCES == set(SOURCE_REGISTRY) == active


def test_source_reporting_ignores_enabled_sources_without_targets():
    empty = preferences(
        **{k: {"enabled": True} for k in ("twitter", "telegram", "bluesky", "mastodon", "openbb")},
        reddit={"enabled": True, "users": [{"username": "editor", "enabled": False}]},
        github=[{"type": "trending", "enabled": False}],
        hackernews={"enabled": False},
    )
    assert adapter.get_enabled_sources(empty) == []
    empty.sources.twitter.mode = "trends"
    assert adapter.get_enabled_sources(empty) == ["twitter"]


@pytest.mark.parametrize("source", sorted(SOURCE_REGISTRY))
def test_mcp_filter_and_reporting_support_every_registered_source(source, catalog):
    assert set(adapter.get_enabled_sources(catalog)) == set(SOURCE_REGISTRY)
    isolated, chosen, rejected = adapter.apply_source_filter(catalog, [source])
    assert (chosen, rejected) == ([source], [])
    assert adapter.get_enabled_sources(isolated) == [source]


def article(**overrides):
    return ContentItem(
        id="v2", source_type="hackernews", title="Launch",
        url="https://stories.example.org/v2", published_at="2025-08-02T10:15:00Z",
        **overrides,
    )


def test_mcp_item_round_trip_keeps_typed_comments_and_body_separate():
    original = article(content="正文", comments=[
        Comment(author="Lin", text="Feedback", score=13, replies=2, source_type="reddit")
    ])
    payload = json.loads(json.dumps(adapter.items_to_dicts([original])))
    assert payload[0]["content"] == "正文"
    assert payload[0]["comments"][0]["text"] == "Feedback"
    restored, = adapter.dicts_to_items(payload)
    assert isinstance(restored.comments[0], Comment)
    assert restored == original
    assert adapter.get_source_counts([original, restored]) == {"hackernews": 2}


def test_mcp_legacy_payload_defaults_comments_and_does_not_migrate_inline_text():
    body = "Article\n\nTop comments:\n- Original quotation"
    legacy = article(content=body).model_dump(mode="json", exclude={"comments"})
    restored, = adapter.dicts_to_items([legacy])
    assert restored.content == body
    assert restored.comments == []
