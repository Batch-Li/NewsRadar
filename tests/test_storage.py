"""Configuration round trips and filesystem guarantees for local archives."""

import json
import os

import pytest
from pydantic import ValidationError

from src.models import AIConfig, Config
from src.storage.manager import ConfigError, StorageManager, _expand_env_vars, safe_output_path


def settings():
    return {
        "ai": {"provider": "openai", "model": "offline", "api_key_env": "NR_MODEL_TEST"},
        "sources": {"rss": [{"name": "Daily", "url": "https://news.example.org/index"}]},
    }


def write_settings(root, data):
    target = root / "config.json"
    target.write_text(json.dumps(data), encoding="utf-8")
    return target


def test_load_config_missing_file(tmp_path):
    with pytest.raises(FileNotFoundError, match=r"config\.json"):
        StorageManager(str(tmp_path)).load_config()


def test_load_config_invalid_json(tmp_path):
    (tmp_path / "config.json").write_text('{"ai":')
    with pytest.raises(ConfigError, match="JSON"):
        StorageManager(str(tmp_path)).load_config()


def test_load_config_validation_failure(tmp_path):
    write_settings(tmp_path, {"ai": settings()["ai"]})
    with pytest.raises(ConfigError, match="sources"):
        StorageManager(str(tmp_path)).load_config()


def test_load_config_success(tmp_path):
    file = write_settings(tmp_path, settings())
    storage = StorageManager(str(tmp_path))
    config = storage.load_config()
    assert config == Config(**settings())
    baseline = file.read_bytes()
    config.ai.model = "revised"
    assert storage.save_config(config) == file
    assert file.with_suffix(".json.bak").read_bytes() == baseline
    assert storage.load_config().ai.model == "revised"


@pytest.mark.parametrize(("legacy_key", "legacy_value"), [
    ("version", "1.0"), ("filtering", {"ai_score_threshold": 4}),
])
def test_config_rejects_removed_top_level_fields(legacy_key, legacy_value):
    with pytest.raises(ValidationError, match=legacy_key):
        Config(**settings(), **{legacy_key: legacy_value})


def test_custom_config_path_overrides_data_directory(tmp_path):
    alternate = tmp_path / "alternate.json"
    alternate.write_text(json.dumps(settings()))
    write_settings(tmp_path, {})
    store = StorageManager(str(tmp_path), config_path=str(alternate))
    assert store.load_config().ai.model == "offline"
    archive = store.save_daily_summary("2025-10-01", "晨报", language="zh")
    assert archive == tmp_path.resolve() / "summaries" / "newsradar-2025-10-01-zh.md"
    assert archive.read_text(encoding="utf-8") == "晨报"


def test_save_config_creates_custom_config_parent(tmp_path):
    dest = tmp_path / "local" / "prefs" / "reader.json"
    store = StorageManager(str(tmp_path), str(dest))
    store.save_config(Config(**settings()), backup=False)
    assert json.loads(dest.read_text())["ai"]["model"] == "offline"
    assert set(dest.parent.iterdir()) == {dest}


class TestExpandEnvVars:
    def test_expands_simple_reference(self, monkeypatch):
        monkeypatch.setenv("NR_BRANCH", "press")
        assert _expand_env_vars("${NR_BRANCH}") == "press"

    def test_expands_multiple_references_in_one_string(self, monkeypatch):
        monkeypatch.setenv("NR_BRANCH", "night")
        monkeypatch.setenv("NR_ISSUE", "3")
        assert _expand_env_vars("${NR_BRANCH}/${NR_ISSUE}/${NR_BRANCH}") == "night/3/night"

    def test_leaves_unset_var_as_placeholder(self, monkeypatch):
        monkeypatch.delenv("NR_MISSING_VAR", raising=False)
        assert _expand_env_vars("key=${NR_MISSING_VAR}") == "key=${NR_MISSING_VAR}"

    def test_ignores_non_matching_patterns(self):
        value = "$NR_ISSUE ${NR-ISSUE} $(NR_ISSUE) ${NR_ISSUE:-3}"
        assert _expand_env_vars(value) == value

    def test_recurses_into_dict(self, monkeypatch):
        monkeypatch.setenv("NR_LANG", "zh")
        assert _expand_env_vars({"locale": "${NR_LANG}"}) == {"locale": "zh"}

    def test_recurses_into_list(self, monkeypatch):
        monkeypatch.setenv("NR_LANG", "fr")
        assert _expand_env_vars(["ja", "${NR_LANG}", 2]) == ["ja", "fr", 2]

    def test_preserves_non_string_leaves(self):
        for item in (None, 101, 0.5, False):
            assert _expand_env_vars(item) is item

    def test_deeply_nested(self, monkeypatch):
        monkeypatch.setenv("NR_PATH", "top")
        raw = {"items": [{"paths": ["/${NR_PATH}"]}]}
        assert _expand_env_vars(raw) == {"items": [{"paths": ["/top"]}]}


def test_load_config_expands_env_vars_in_ai_base_url(tmp_path, monkeypatch):
    monkeypatch.setenv("NR_HOST", "api.example.org")
    raw = settings()
    raw["ai"]["base_url"] = "https://${NR_HOST}/v2"
    write_settings(tmp_path, raw)
    assert StorageManager(str(tmp_path)).load_config().ai.base_url == "https://api.example.org/v2"


@pytest.mark.parametrize("language", ["it", "pt-BR", "zh_Hant", "es-419", "zh-Hans-CN"])
def test_ai_config_accepts_normal_language_codes(language):
    ai = AIConfig(**settings()["ai"], languages=[language])
    assert ai.languages == [language]


@pytest.mark.parametrize("language", ["", "../news", "en\\x", "xy/zh", "en.", "a b", "en\n", "en-"])
def test_ai_config_rejects_unsafe_language_codes(language):
    with pytest.raises(ValidationError, match="languages"):
        AIConfig(**settings()["ai"], languages=["fr", language])


def test_save_config_keeps_env_var_references(tmp_path, monkeypatch):
    monkeypatch.setenv("NR_ROUTE", "first-route")
    raw = settings()
    raw["ai"]["base_url"] = "https://api.example.org/${NR_ROUTE}"
    target = write_settings(tmp_path, raw)
    store = StorageManager(str(tmp_path))
    config = store.load_config()
    config.ai.model = "another-model"
    store.save_config(config)
    assert "first-route" not in target.read_text()
    assert json.loads(target.read_text())["ai"]["base_url"] == raw["ai"]["base_url"]
    monkeypatch.setenv("NR_ROUTE", "next-route")
    assert store.load_config().ai.base_url.endswith("/next-route")


def test_save_config_keeps_env_var_reference_of_a_renamed_source(tmp_path, monkeypatch):
    monkeypatch.setenv("NR_FEED_ARG", "sample-private-value")
    raw = settings()
    private_feed = {"name": "Private", "url": "https://news.example.org/items?k=${NR_FEED_ARG}"}
    raw["sources"]["rss"].append(private_feed)
    target = write_settings(tmp_path, raw)
    storage = StorageManager(str(tmp_path))
    config = storage.load_config()
    config.sources.rss.reverse()
    config.sources.rss[0].name = "Revised"
    storage.save_config(config)
    saved = json.loads(target.read_text())["sources"]["rss"]
    assert saved[0]["url"] == private_feed["url"]
    assert saved[0]["name"] == "Revised"
    assert "sample-private-value" not in target.read_text()


@pytest.mark.parametrize("content", ['{"x":', 'null', '{"ai":{}}', '[]'])
def test_save_config_does_not_replace_a_config_it_cannot_read(tmp_path, content):
    path = tmp_path / "config.json"
    path.write_text(content)
    with pytest.raises(ConfigError):
        StorageManager(str(tmp_path)).save_config(Config(**settings()))
    assert path.read_text() == content


def test_save_daily_summary_defensively_rejects_path_escape(tmp_path):
    store = StorageManager(str(tmp_path))
    with pytest.raises(ValueError):
        store.save_daily_summary("2025-12-10", "body", "zh/../../../escape")
    assert not (tmp_path / "escape.md").exists()


@pytest.mark.parametrize("output", ["reports", "exports"])
def test_safe_output_path_rejects_escape_from_other_output_roots(tmp_path, output):
    folder = tmp_path / output
    folder.mkdir()
    for target in ("../other.md", str(tmp_path / "other.md")):
        with pytest.raises(ValueError):
            safe_output_path(folder, target)
    assert safe_output_path(folder, "safe.md") == folder.resolve() / "safe.md"


def fail_replace(src, dst):
    raise OSError("simulated write conflict")


def test_save_daily_summary_replace_failure_preserves_destination(tmp_path, monkeypatch):
    manager = StorageManager(str(tmp_path))
    original = manager.save_daily_summary("2025-03-01", "original")
    monkeypatch.setattr(os, "replace", fail_replace)
    with pytest.raises(OSError, match="write conflict"):
        manager.save_daily_summary("2025-03-01", "replacement")
    assert original.read_text() == "original"
    assert list(original.parent.iterdir()) == [original]


def test_save_subscribers_replace_failure_preserves_destination(tmp_path, monkeypatch):
    manager = StorageManager(str(tmp_path))
    manager.add_subscriber("first@example.org")
    before = set(tmp_path.iterdir())
    monkeypatch.setattr(os, "replace", fail_replace)
    with pytest.raises(OSError, match="write conflict"):
        manager.add_subscriber("second@example.org")
    assert manager.load_subscribers() == ["first@example.org"]
    assert set(tmp_path.iterdir()) == before
