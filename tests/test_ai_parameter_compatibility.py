"""Verify bounded retries at the HTTP boundary, including SDK body merging."""

import asyncio
import json

import httpx
import openai
import pytest

from src.ai.client import create_ai_client
from src.models import AIConfig


HEAT = "Unsupported value: 'temperature' does not support 0 with this model."
LEGACY = "Unsupported parameter: 'max_tokens'"
MODERN = "Unsupported parameter: 'max_completion_tokens'"


@pytest.fixture
def endpoint(monkeypatch):
    monkeypatch.setenv("RADAR_RETRY_TEST", "offline")
    sent = []
    responses = []

    async def send(_client, request, **kwargs):
        sent.append(json.loads(request.content))
        code, detail = responses.pop(0) if responses else (200, None)
        if detail:
            data = {"error": {"message": detail, "type": "invalid_request_error"}}
        elif request.url.path.endswith("/messages"):
            data = {
                "role": "assistant", "stop_reason": "end_turn",
                "content": [{"type": "text", "text": "valid"}],
            }
        else:
            data = {"choices": [{"message": {"content": "valid"}, "finish_reason": "stop"}]}
        return httpx.Response(code, request=request, json=data)

    monkeypatch.setattr(httpx.AsyncClient, "send", send)

    def build(*errors, provider="openai", model="private", extra=None):
        responses.extend(errors)
        cfg = AIConfig(
            provider=provider, model=model, api_key_env="RADAR_RETRY_TEST",
            base_url="https://test.invalid/v1", extra_body=extra, temperature=0.28,
        )
        return create_ai_client(cfg)

    return build, sent


def ask(adapter, **options):
    return asyncio.run(adapter.complete("Rules", "Headline", **options))


@pytest.mark.parametrize("provider", ["openai", "anthropic", "minimax"])
def test_disabled_temperature_is_local_to_one_client(endpoint, provider):
    build, sent = endpoint
    options = {"temperature": 0.72, "custom": {"language": "zh"}}
    adapter = build((400, "temperature is deprecated for this model"), provider=provider, extra=options)
    assert ask(adapter) == ask(adapter, temperature=0) == "valid"
    assert ask(build(provider=provider)) == "valid"
    assert [body.get("temperature") for body in sent] == [0.72, None, None, 0.28]
    assert all("temperature" not in body for body in sent[1:3])
    assert all(body["custom"] == {"language": "zh"} for body in sent[:3])
    assert options["temperature"] == 0.72


@pytest.mark.parametrize("first,second", [(HEAT, LEGACY), (LEGACY, HEAT)])
@pytest.mark.parametrize("status", [400, 422])
def test_independent_rejections_and_override_follow_one_another(endpoint, first, second, status):
    build, sent = endpoint
    adapter = build((status, first), (status, second), extra={"max_tokens": 121, "seed": 5})
    assert ask(adapter, temperature=0) == ask(adapter, max_tokens=88) == "valid"
    assert len(sent) == 4
    assert [body.get("temperature") for body in sent] == [0, None if first == HEAT else 0, None, None]
    assert [body.get("max_tokens") for body in sent] == [121, 121 if first == HEAT else None, None, None]
    for body in sent:
        assert body["seed"] == 5
        assert body["messages"] == sent[0]["messages"]
        assert ("max_tokens" in body) != ("max_completion_tokens" in body)
        assert body.get("max_tokens", body.get("max_completion_tokens")) == 121


def test_modern_model_name_can_be_an_alias_for_a_legacy_endpoint(endpoint):
    build, sent = endpoint
    adapter = build((400, MODERN), model="gpt-5-local")
    assert ask(adapter, max_tokens=81) == ask(adapter, max_tokens=135) == "valid"
    assert sent[0]["max_completion_tokens"] == 81
    assert [body["max_tokens"] for body in sent[1:]] == [81, 135]
    assert all("max_completion_tokens" not in body for body in sent[1:])


@pytest.mark.parametrize("message", [
    "Input exceeds context window",
    "Unsupported parameter: 'max_tokens_per_minute'",
    "Unsupported parameter: 'tools'. The supplied temperature is valid.",
    "max_tokens must be a positive integer",
])
def test_other_request_errors_do_not_change_next_request(endpoint, message):
    build, sent = endpoint
    adapter = build((400, message))
    with pytest.raises(openai.BadRequestError):
        ask(adapter)
    assert len(sent) == 1
    assert ask(adapter) == "valid"
    assert sent[0] == sent[1]
    assert sent[1]["temperature"] == 0.28 and "max_tokens" in sent[1]


@pytest.mark.parametrize("first,second", [(LEGACY, MODERN), (HEAT, "Invalid messages"), (HEAT, HEAT)])
def test_second_rejection_terminates_when_no_new_parameter_can_change(endpoint, first, second):
    build, sent = endpoint
    adapter = build((400, first), (400, second))
    with pytest.raises(openai.BadRequestError) as caught:
        ask(adapter)
    assert second in str(caught.value)
    assert len(sent) == 2
