"""Treat recommendations as untrusted structured model output."""

import json
from unittest.mock import AsyncMock, Mock

import pytest

from src.models import AIConfig
from src.setup import ai_recommend


@pytest.fixture
def recommend(monkeypatch):
    config = AIConfig(provider="ollama", model="dry-run", api_key_env="")
    complete = AsyncMock()
    factory = Mock(return_value=Mock(complete=complete))
    monkeypatch.setattr(ai_recommend, "create_ai_client", factory)

    def run(response):
        complete.return_value = response
        existing = [{"type": "rss", "description": "Tide tables", "config": {}}]
        result = ai_recommend.get_ai_recommendations_sync(config, "ocean currents", existing)
        factory.assert_called_once_with(config)
        complete.assert_awaited_once()
        prompt = complete.await_args.kwargs["user"]
        assert "ocean currents" in prompt and "Tide tables" in prompt
        return result

    return run


@pytest.mark.parametrize(
    "answer",
    ["not json", "null", "[]", "{}", '{"sources":"rss"}', '{"sources":[null, {}, 3, []]}'],
)
def test_invalid_recommendations_leave_manual_selection_available(recommend, answer):
    assert recommend(answer) == []


def test_valid_candidates_retain_order_and_are_marked_as_generated(recommend):
    feed = {"type": "rss", "config": {"name": "Tides", "url": "https://ocean.example/rss"}}
    project = {"type": "github_repo", "config": {"owner": "coast", "repo": "atlas"}}
    answer = {"sources": [
        None,
        feed,
        {"type": "telegram", "config": "not a mapping"},
        {"type": "unknown", "config": {}},
        project,
    ]}
    assert recommend(json.dumps(answer)) == [{**entry, "origin": "ai"} for entry in (feed, project)]
