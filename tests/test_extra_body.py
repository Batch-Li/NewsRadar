"""Optional endpoint fields must stay on their configured connection."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from pydantic import ValidationError

from src.ai import client
from src.models import AIConfig


@pytest.fixture
def connection(monkeypatch):
    monkeypatch.setenv("RADAR_EXTRA_KEY", "offline")
    monkeypatch.setenv("RADAR_EXTRA_URL", "https://extra.invalid")
    return AIConfig(
        provider="openai", api_key_env="RADAR_EXTRA_KEY", model="desk",
        azure_endpoint_env="RADAR_EXTRA_URL", api_version="2024-10-21",
        extra_body={"chat_template_kwargs": {"enable_thinking": False}, "seed": 19},
    )


@pytest.mark.parametrize("provider,sdk", [("azure", "AsyncAzureOpenAI"), ("openai", "AsyncOpenAI")])
@pytest.mark.parametrize("with_fields", [False, True])
def test_optional_provider_fields_are_passed_to_sdk(connection, provider, sdk, with_fields):
    connection.provider = client.AIProvider(provider)
    if not with_fields:
        connection.extra_body = None
    with patch.object(client, sdk) as constructor:
        request = AsyncMock(return_value=SimpleNamespace(choices=[], usage=None))
        constructor.return_value.chat.completions.create = request
        adapter = client.create_ai_client(connection)
        assert asyncio.run(adapter.complete("rules", "text")) == ""

    fields = request.await_args.kwargs
    if with_fields:
        assert fields["extra_body"] == connection.extra_body
    else:
        assert "extra_body" not in fields


def test_anthropic_collects_visible_text_and_allows_long_generation(connection):
    connection.provider = client.AIProvider.ANTHROPIC
    blocks = [
        SimpleNamespace(type="thinking", thinking="private"),
        SimpleNamespace(type="text", text="one "),
        SimpleNamespace(type="text", text="two"),
    ]
    with patch.object(client, "AsyncAnthropic") as constructor:
        request = AsyncMock(return_value=SimpleNamespace(content=blocks, usage=None, stop_reason="end_turn"))
        constructor.return_value.messages.create = request
        adapter = client.create_ai_client(connection)
        assert asyncio.run(adapter.complete("rules", "text", max_tokens=16384)) == "one two"
        assert constructor.call_args.kwargs["timeout"].read >= 600
        body = request.await_args.kwargs
        assert body["system"] == "rules" and body["max_tokens"] == 16384
        for key, value in connection.extra_body.items():
            assert body["extra_body"][key] == value


def test_gemini_rejects_custom_fields_before_calling_sdk(connection):
    connection.provider = client.AIProvider.GEMINI
    with patch.object(client.genai, "Client") as constructor:
        with pytest.raises(ValueError, match="extra_body"):
            client.create_ai_client(connection)
        constructor.assert_not_called()


@pytest.mark.parametrize("invalid", [True, ["seed"], '{"seed":2}', 0])
def test_json_object_required(connection, invalid):
    with pytest.raises(ValidationError, match="extra_body"):
        AIConfig.model_validate({**connection.model_dump(), "extra_body": invalid})


def test_options_follow_owner_even_when_it_is_not_first(connection):
    connection.provider_chain = "deepseek, openai, gemini"
    chain = client.create_ai_client(connection)
    assert [entry.extra_body for entry in chain.configs] == [None, connection.extra_body, None]
