"""Construction, diagnostics and OpenAI-compatible gateway conventions."""

import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import httpx
import pytest

from src.ai import client
from src.models import AIConfig, AIProvider


@pytest.mark.parametrize("provider,explicit,expected", [
    ("minimax", None, "https://api.minimax.io/v1"),
    ("minimax", "https://api.minimax.cn/v1", "https://api.minimax.cn/v1"),
    ("minimax", "https://relay.invalid/v2", "https://relay.invalid/v2"),
    ("deepseek", None, "https://api.deepseek.com"),
    ("atlascloud", None, "https://api.atlascloud.ai/v1"),
    ("ali", None, "https://dashscope.aliyuncs.com/compatible-mode/v1"),
])
def test_gateway_selection(monkeypatch, provider, explicit, expected):
    monkeypatch.setenv("RADAR_GATEWAY_TEST", "offline")
    cfg = AIConfig(provider=provider, model="unit", api_key_env="RADAR_GATEWAY_TEST", base_url=explicit)
    assert cfg.provider is AIProvider[provider.upper()]
    with patch.object(client, "AsyncOpenAI") as sdk:
        assert isinstance(client.create_ai_client(cfg), client.OpenAIClient)
        assert sdk.call_args.kwargs["api_key"] == "offline"
        assert sdk.call_args.kwargs["base_url"] == expected


@pytest.mark.parametrize("reference", ["UNIT_KEY_MISSING", "sk-unit-example-only", "sk_unit_example_only"])
def test_missing_key_guidance_never_repeats_the_input(reference, monkeypatch, caplog):
    monkeypatch.delenv(reference, raising=False)
    cfg = AIConfig(provider="minimax", model="local", api_key_env=reference)
    with patch.object(client, "AsyncOpenAI") as sdk, pytest.raises(ValueError) as issue:
        client.create_ai_client(cfg)
    sdk.assert_not_called()
    message = str(issue.value)
    assert "api_key_env" in message and "MINIMAX_API_KEY" in message
    assert reference not in message + caplog.text


@pytest.mark.parametrize("env_name,value,explicit,expected", [
    (None, None, None, "http://localhost:11434/v1"),
    ("OLLAMA_HOST", "gateway.invalid:9911", None, "http://gateway.invalid:9911/v1"),
    ("OLLAMA_BASE_URL", "https://a.invalid/v1/", None, "https://a.invalid/v1"),
    ("NEWSRADAR_OLLAMA_BASE_URL", "https://a.invalid/sub", None, "https://a.invalid/sub/v1"),
    ("OLLAMA_HOST", "b.invalid", "https://c.invalid/", "https://c.invalid/v1"),
])
def test_ollama_normalizes_the_selected_address(monkeypatch, env_name, value, explicit, expected):
    for key in ("NEWSRADAR_OLLAMA_BASE_URL", "OLLAMA_BASE_URL", "OLLAMA_HOST"):
        monkeypatch.delenv(key, raising=False)
    if env_name:
        monkeypatch.setenv(env_name, value)
    cfg = AIConfig(provider="ollama", model="local", base_url=explicit, api_key_env="")
    with patch.object(client, "AsyncOpenAI") as sdk:
        client.create_ai_client(cfg)
        assert sdk.call_args.kwargs["base_url"] == expected


@pytest.mark.parametrize("provider,temperature", [("openai", 0), ("minimax", 0.01)])
def test_json_mode_and_zero_temperature_depend_on_gateway(monkeypatch, provider, temperature):
    monkeypatch.setenv("RADAR_CHAT_TEST", "offline")
    cfg = AIConfig(provider=provider, model="plain", api_key_env="RADAR_CHAT_TEST", temperature=0.33)
    answer = SimpleNamespace(message=SimpleNamespace(content="brief"), finish_reason="stop")
    request = AsyncMock(return_value=SimpleNamespace(choices=[answer], usage=None))
    with patch.object(client, "AsyncOpenAI") as sdk:
        sdk.return_value.chat.completions.create = request
        adapter = client.create_ai_client(cfg)
        assert asyncio.run(adapter.complete("summarize", "news")) == "brief"
        assert asyncio.run(adapter.complete("summarize", "news", temperature=0)) == "brief"
    first, second = (entry.kwargs for entry in request.await_args_list)
    assert first["temperature"] == 0.33 and second["temperature"] == temperature
    if provider == "openai":
        assert first["response_format"] == {"type": "json_object"}
    else:
        assert "response_format" not in first


@pytest.mark.parametrize("domain", ["api.minimax.io", "api.minimax.cn"])
def test_anthropic_compatibility_uses_messages_route(domain, monkeypatch):
    seen = []

    async def intercept(_client, request, **options):
        seen.append((str(request.url), json.loads(request.content)))
        return httpx.Response(200, request=request, json={
            "content": [{"type": "text", "text": "ready"}], "stop_reason": "end_turn",
        })

    monkeypatch.setattr(httpx.AsyncClient, "send", intercept)
    monkeypatch.setenv("RADAR_MESSAGES_TEST", "offline")
    base = f"https://{domain}/anthropic"
    cfg = AIConfig(provider="minimax", model="regional", api_key_env="RADAR_MESSAGES_TEST", base_url=base)
    adapter = client.create_ai_client(cfg)
    assert isinstance(adapter, client.AnthropicClient)
    assert asyncio.run(adapter.complete("summarize", "story")) == "ready"
    (url, body), = seen
    assert url == base + "/v1/messages"
    assert body["model"] == "regional" and body["system"] == "summarize"


@pytest.mark.parametrize("error", [
    "Temperature is unsupported",
    "temperature: extra inputs are not permitted",
    "Only the default temperature is supported",
    "temperature is deprecated for this model",
])
def test_known_temperature_rejections(error):
    assert client._is_temperature_unsupported(error)
