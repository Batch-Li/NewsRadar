"""Azure deployments use an endpoint and a version supplied by the user."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import httpx
import pytest
from openai import BadRequestError

from src.ai import client
from src.models import AIConfig


@pytest.fixture
def azure(monkeypatch):
    monkeypatch.setenv("RADAR_UNIT_KEY", "synthetic")
    monkeypatch.setenv("RADAR_UNIT_ENDPOINT", "https://deployment.invalid")
    return AIConfig(
        provider="azure", model="desk-east", api_key_env="RADAR_UNIT_KEY",
        azure_endpoint_env="RADAR_UNIT_ENDPOINT", api_version="2024-10-21",
    )


@pytest.mark.parametrize("missing", ["RADAR_UNIT_KEY", "RADAR_UNIT_ENDPOINT", "api_version", "azure_endpoint_env"])
def test_invalid_connection_fails_before_sdk_initialization(azure, monkeypatch, missing):
    if missing.isupper():
        monkeypatch.delenv(missing)
    else:
        setattr(azure, missing, None)
    with patch.object(client, "AsyncAzureOpenAI") as constructor:
        with pytest.raises(ValueError):
            client.create_ai_client(azure)
        constructor.assert_not_called()


@pytest.mark.parametrize("deployment", ["desk-east", "gpt-5-batch"])
def test_deployment_and_budget_survive_capability_discovery(azure, deployment):
    azure.model = deployment
    answer = SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content="result"), finish_reason="stop")],
        usage=None,
    )
    rejected = BadRequestError(
        "Unsupported parameter: 'max_tokens'",
        response=httpx.Response(400, request=httpx.Request("POST", "https://deployment.invalid")),
        body=None,
    )
    responses = [answer, answer]
    if deployment == "desk-east":
        responses.insert(0, rejected)
    create = AsyncMock(side_effect=responses)
    with patch.object(client, "AsyncAzureOpenAI") as constructor:
        constructor.return_value.chat.completions.create = create
        adapter = client.create_ai_client(azure)
        assert isinstance(adapter, client.AzureOpenAIClient)
        connection = constructor.call_args.kwargs
        assert connection["api_key"] == "synthetic"
        assert connection["azure_endpoint"] == "https://deployment.invalid"
        assert connection["api_version"] == azure.api_version
        for budget in (190, 235):
            assert asyncio.run(adapter.complete("summarize", "story", max_tokens=budget)) == "result"

    sent = [entry.kwargs for entry in create.await_args_list]
    assert len(sent) == len(responses)
    assert all(entry["model"] == deployment for entry in sent)
    if deployment == "desk-east":
        assert sent[0]["max_tokens"] == 190
        assert "max_completion_tokens" not in sent[0]
    assert [item["max_completion_tokens"] for item in sent[-2:]] == [190, 235]
    assert all("max_tokens" not in item for item in sent[-2:])
