"""Exercise the optional LiteLLM integration without installing a provider."""

import asyncio
import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

import pytest

from src.ai import client
from src.mcp.service import NewsRadarPipelineService, PipelineContext
from src.models import AIConfig, Config
from src.setup import wizard


class RejectedRequest(Exception):
    pass


def response(text):
    first = SimpleNamespace(message=SimpleNamespace(content=text), finish_reason="stop")
    return SimpleNamespace(
        choices=[first], usage=SimpleNamespace(prompt_tokens=17, completion_tokens=5),
    )


@pytest.fixture
def completion(monkeypatch):
    shim = ModuleType("litellm")
    shim.BadRequestError = RejectedRequest
    shim.acompletion = AsyncMock(return_value=response("accepted"))
    monkeypatch.setitem(sys.modules, "litellm", shim)
    monkeypatch.delenv("RADAR_UNIT_PROXY_KEY", raising=False)
    monkeypatch.setattr(client, "record_usage", Mock())
    return shim.acompletion


def configure(**overrides):
    options = dict(provider="litellm", model="vendor/chat", api_key_env="", temperature=0.41, max_tokens=730)
    return AIConfig(**{**options, **overrides})


def ask(adapter, **kwargs):
    return asyncio.run(adapter.complete("Sort", "headlines", **kwargs))


def test_direct_calls_preserve_provider_model_and_per_call_limits(completion):
    adapter = client.create_ai_client(configure())
    assert isinstance(adapter, client.LiteLLMClient)
    assert ask(adapter, max_tokens=31, temperature=0) == "accepted"
    assert ask(adapter) == "accepted"
    first, second = (invocation.kwargs for invocation in completion.await_args_list)
    assert (first["max_tokens"], first["temperature"]) == (31, 0)
    assert (second["max_tokens"], second["temperature"]) == (730, 0.41)
    assert first["model"] == "vendor/chat"
    assert first["messages"] == [
        {"role": "system", "content": "Sort"}, {"role": "user", "content": "headlines"},
    ]
    assert first["response_format"] == {"type": "json_object"}
    assert first["drop_params"] is True
    assert {"api_key", "api_base"}.isdisjoint(first)


@pytest.mark.parametrize("name", ["routing/team", "litellm_proxy/routing/team"])
def test_proxy_model_has_a_single_prefix_and_flat_options(completion, monkeypatch, name):
    monkeypatch.setenv("RADAR_UNIT_PROXY_KEY", "offline")
    cfg = configure(
        model=name, api_key_env="RADAR_UNIT_PROXY_KEY", base_url="https://proxy.invalid",
        extra_body={"seed": 7, "metadata": {"job": "digest"}},
    )
    assert ask(client.create_ai_client(cfg)) == "accepted"
    sent = completion.await_args.kwargs
    assert sent["model"] == "litellm_proxy/routing/team"
    assert sent["api_key"] == "offline" and sent["api_base"] == cfg.base_url
    assert sent["seed"] == 7 and sent["metadata"] == {"job": "digest"}


def test_temperature_retry_is_remembered_for_later_overrides(completion):
    completion.side_effect = [
        RejectedRequest("temperature is not supported"), response("first"), response("second"),
    ]
    adapter = client.create_ai_client(configure())
    assert ask(adapter) == "first"
    assert ask(adapter, temperature=0) == "second"
    first, retry, later = (item.kwargs for item in completion.await_args_list)
    assert "temperature" not in retry and retry == later
    assert first == {**retry, "temperature": 0.41}


def test_other_sdk_rejections_propagate(completion):
    completion.side_effect = RejectedRequest("Invalid message role")
    with pytest.raises(RejectedRequest, match="Invalid message role"):
        ask(client.create_ai_client(configure()))
    assert completion.await_count == 1


def test_empty_content_still_accounts_for_usage(completion):
    completion.side_effect = [response(None), SimpleNamespace(choices=[], usage=None)]
    adapter = client.create_ai_client(configure())
    with patch.object(client, "record_usage") as record:
        assert ask(adapter) == ""
        record.assert_called_once_with("litellm", input_tokens=17, output_tokens=5)
        assert ask(adapter) == ""


def test_optional_package_error_provides_installation_hint(monkeypatch):
    monkeypatch.setitem(sys.modules, "litellm", None)
    with pytest.raises(ValueError, match=r"(install|--extra).*litellm"):
        client.create_ai_client(configure())


@pytest.mark.parametrize("proxy", ["", "https://proxy.invalid/v1"])
def test_setup_allows_delegating_credentials_to_the_underlying_provider(proxy, monkeypatch):
    def choose(prompt, *, default, **kwargs):
        if "litellm" in kwargs.get("choices", ()):
            return "litellm"
        if "proxy" in prompt.lower():
            return proxy
        if "key" in prompt.lower():
            return ""
        return default

    monkeypatch.delenv("LITELLM_API_KEY", raising=False)
    with (
        patch.object(wizard.Prompt, "ask", side_effect=choose),
        patch.object(wizard.Confirm, "ask", return_value=False),
        patch.object(wizard, "console"),
    ):
        cfg = wizard.configure_ai()
    assert cfg.provider.value == "litellm"
    assert cfg.api_key_env == "" and cfg.base_url == (proxy or None)
    assert wizard._ai_recommendations_available(cfg)


@pytest.mark.parametrize("key,present", [("", False), ("RADAR_UNIT_PROXY_KEY", False), ("RADAR_UNIT_PROXY_KEY", True)])
def test_mcp_checks_only_configured_credentials(tmp_path, monkeypatch, key, present):
    if present:
        monkeypatch.setenv(key, "offline")
    elif key:
        monkeypatch.delenv(key, raising=False)
    config = Config(ai=configure(api_key_env=key), sources={})
    context = PipelineContext(Path(__file__).resolve().parents[1], tmp_path / "config.json", config)
    service = NewsRadarPipelineService(runs_root=tmp_path)
    with patch.object(service, "_build_context", return_value=(context, [], [])):
        status = asyncio.run(service.validate_config())
    assert status["missing_env"] == ([key] if key and not present else [])
