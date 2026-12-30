"""Profile discovery, route validation and separation of runtime settings."""

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from src.models import Config, ProfileSettingsConfig, RSSSourceConfig
from src.processing import profiles
from src.processing.profiles import ProfileRegistry


@pytest.fixture
def config():
    return Config(
        ai={"model": "local", "provider": "openai", "api_key_env": "UNUSED"},
        sources={},
    )


@pytest.fixture
def workspace(tmp_path, config):
    config.processing.profiles_dir = "sections"
    config.processing.default_profile = "oceans"
    module = tmp_path / "sections" / "oceans"
    module.mkdir(parents=True)
    for task in ["match", "rank", "publish"]:
        (module / f"{task}.md").write_text(f"Guide for {task}", encoding="utf-8")

    def write(**changes):
        spec = {
            "id": "oceans",
            "name": "Marine science",
            "display_names": {"zh": "海洋科学"},
            "match": "match.md",
            "analysis": "rank.md",
            "enrichment": {"prompt": "publish.md", "blocks": [{"id": "field-notes"}]},
            **changes,
        }
        (module / "profile.json").write_text(json.dumps(spec), encoding="utf-8")
        return ProfileRegistry.from_config(config, base_dir=tmp_path)

    return write


def test_workspace_resolution_preserves_relative_config(config, workspace):
    before = config.model_dump()
    registry = workspace()
    assert config.model_dump() == before
    assert registry.ids == {"oceans"}
    profile = registry.get("oceans")
    assert (profile.match_prompt, profile.analysis_prompt, profile.enrichment_prompt) == (
        "Guide for match", "Guide for rank", "Guide for publish"
    )
    assert registry.names["oceans"] == {"default": "Marine science", "zh": "海洋科学"}


@pytest.mark.parametrize("packaged", [False, True])
def test_builtin_catalog_and_packaged_fallback(config, tmp_path, monkeypatch, packaged):
    root = Path(__file__).resolve().parents[1]
    if packaged:
        monkeypatch.setattr(profiles, "BUILTIN_PROFILES_DIR", root / "profiles")
        monkeypatch.chdir(tmp_path)
    registry = ProfileRegistry.from_config(config, base_dir=tmp_path if packaged else root)
    assert {"tech-news", "tech-blog", "finance-news", "science-news", "social-trends"} <= registry.ids
    assert registry.get("tech-blog").definition.content.sampling == "head-middle-tail"
    assert registry.names["tech-news"]["zh"] == "科技新闻"
    assert registry.candidate_ids([" tech-blog ", "tech-news"]) == ("tech-blog", "tech-news")
    for entry in registry.profiles:
        assert entry.id in registry.ids
        assert all(text.strip() for text in (
            entry.analysis_prompt, entry.match_prompt, entry.enrichment_prompt
        ))
        assert entry.definition.enrichment.blocks


@pytest.mark.parametrize("field", ["match", "analysis"])
def test_prompt_must_stay_within_its_own_profile(tmp_path, workspace, field):
    (tmp_path / "sections" / "outside.md").write_text("unrelated")
    with pytest.raises(ValueError, match="(?i)profile directory"):
        workspace(**{field: "../outside.md"})


@pytest.mark.parametrize("field,value", [("threshold", 3), ("topic_dedup", False)])
def test_policy_is_not_a_prompt_setting(workspace, field, value):
    with pytest.raises(ValidationError, match=field):
        workspace(**{field: value})


@pytest.mark.parametrize("blocks", [[], [{"id": "check"}, {"id": "check"}], [{"id": "Two Words"}]])
def test_output_block_identifiers_are_required_and_distinct(workspace, blocks):
    with pytest.raises(ValueError):
        workspace(enrichment={"prompt": "publish.md", "blocks": blocks})


@pytest.mark.parametrize(
    "route,message",
    [
        ([], "empty"),
        (["  "], "non-empty"),
        (["tech-blog", " tech-blog "], "unique"),
        (["auto", "tech-news"], "auto"),
        (["tech-news", "ocean-reports"], "ocean-reports"),
        ("unregistered", "unregistered"),
    ],
)
def test_invalid_feed_route_is_rejected_on_loading(config, route, message):
    config.sources.rss = [RSSSourceConfig(name="Reef", url="https://reef.test/feed", profile=route)]
    with pytest.raises(ValueError, match=message):
        ProfileRegistry.from_config(config)


@pytest.mark.parametrize("value", [-0.1, 10.1, float("nan"), float("inf")])
def test_score_threshold_range(value):
    with pytest.raises(ValidationError):
        ProfileSettingsConfig(threshold=value)


def test_default_policy_and_inclusive_bounds():
    settings = ProfileSettingsConfig()
    assert settings.threshold is None and settings.topic_dedup is True
    for score in [0, 10]:
        assert ProfileSettingsConfig(threshold=score).threshold == score
