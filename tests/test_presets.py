import json
from unittest.mock import Mock

import pytest

from src.setup import presets


def catalog(tag="ai"):
    feed = {
        "type": "rss", "description": "Workshop", "tags": [tag],
        "config": {"name": "Workshop", "url": "https://example.org/workshop.xml"},
    }
    return {"domains": [{"id": "workshop", "name": "Workshop", "keywords": ["ai"], "sources": [feed]}]}


@pytest.mark.parametrize(
    "phrase, expected",
    [("chair repair", False), ("mailing lists", False), ("(AI), ML", True), ("Data/AI", True)],
)
def test_short_latin_tags_respect_word_boundaries(phrase, expected):
    data = catalog()
    assert bool(presets.match_domains(phrase, data)) is expected
    assert bool(presets.match_sources(phrase, data)) is expected


@pytest.mark.parametrize(
    "tag, phrase",
    [("ai", "请关注人工智能应用"), ("人工智能", "AI"), ("人工智能", "artificial-intelligence")],
)
def test_aliases_resolve_in_both_directions(tag, phrase):
    data = catalog(tag)
    (candidate, score), = presets.match_sources(phrase, data)
    assert candidate["origin"] == "preset"
    assert candidate["config"]["name"] == "Workshop"
    assert 0 < score <= 1
    assert presets.match_sources(phrase, data, threshold=score + 0.01) == []


def test_overlapping_domains_only_propose_a_feed_once():
    data = catalog()
    second = catalog()["domains"][0]
    second["id"] = "tools"
    second["sources"].append({"type": "github_user", "config": {"username": "coast"}})
    data["domains"].append(second)
    selected = presets.collect_sources_from_domains(presets.match_domains("ai", data))
    assert sorted(entry["type"] for entry in selected) == ["github_user", "rss"]


@pytest.mark.parametrize("prefer_api", [False, True])
def test_saved_presets_work_offline(tmp_path, monkeypatch, prefer_api):
    local = tmp_path / "local.json"
    local.write_text(json.dumps(catalog()), encoding="utf-8")
    fetch = Mock(return_value=None)
    monkeypatch.setattr(presets, "fetch_presets", fetch)
    assert presets.load_presets(str(local), prefer_api=prefer_api) == catalog()
    assert fetch.call_count == int(prefer_api)
