"""Provider finish codes should warn about truncation without losing the text."""

import asyncio
import logging
import sys
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from google.genai.types import FinishReason

from src.ai import client
from src.models import AIConfig


@pytest.mark.parametrize(
    "provider, adapter, complete_code, cutoff_code",
    [
        ("openai", client.OpenAIClient, "stop", "length"),
        ("litellm", client.LiteLLMClient, "stop", "length"),
        ("anthropic", client.AnthropicClient, "end_turn", "max_tokens"),
        ("gemini", client.GeminiClient, FinishReason.STOP, FinishReason.MAX_TOKENS),
    ],
)
@pytest.mark.parametrize("partial", [False, True])
def test_finish_signal(
    provider, adapter, complete_code, cutoff_code, partial, caplog, monkeypatch
):
    code = cutoff_code if partial else complete_code
    text = "The lunar atlas includes"
    if provider == "anthropic":
        reply = SimpleNamespace(
            stop_reason=code, content=[SimpleNamespace(type="text", text=text)], usage=None
        )
    elif provider == "gemini":
        reply = SimpleNamespace(
            candidates=[SimpleNamespace(finish_reason=code)], text=text, usage_metadata=None
        )
    else:
        choice = SimpleNamespace(finish_reason=code, message=SimpleNamespace(content=text))
        reply = SimpleNamespace(choices=[choice], usage=None)

    endpoint = AsyncMock(return_value=reply)
    sdk = Mock()
    sdk.messages.create = sdk.chat.completions.create = sdk.aio.models.generate_content = endpoint
    monkeypatch.setattr(client, "AsyncOpenAI", Mock(return_value=sdk))
    monkeypatch.setattr(client, "AsyncAnthropic", Mock(return_value=sdk))
    monkeypatch.setattr(client.genai, "Client", Mock(return_value=sdk))
    monkeypatch.setitem(sys.modules, "litellm", Mock(acompletion=endpoint))
    monkeypatch.setattr(client.LiteLLMClient, "_do_request", endpoint)
    monkeypatch.setenv("OFFLINE_FIXTURE", "unused")
    cfg = AIConfig(provider=provider, model="demo/atlas", api_key_env="OFFLINE_FIXTURE")

    with caplog.at_level(logging.WARNING, logger=client.__name__):
        answer = asyncio.run(adapter(cfg).complete("Editorial", "Map", max_tokens=531))
    endpoint.assert_awaited_once()
    assert answer == text
    alerts = [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING]
    if partial:
        [message] = alerts
        assert cfg.model in message
        assert "531" in message
        assert "max_tokens" in message
    else:
        assert not alerts
